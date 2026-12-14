"""Native (no Docker) mode for sr_utils, used inside the Radeon cloud workshop image.

A cloud notebook pod has no Docker, so the image ships every piece as a plain process:
  - three `vllm serve` processes (the image's own vLLM), one per model;
  - the vLLM Semantic Router binary, with its decision model on the CPU;
  - the Dashboard backend, on port 9000 (the one port the platform publishes).

`install(ns)` swaps the Docker-based helpers in sr_utils for process-based ones, so the
notebook cells stay the same: sr.start_backend, sr.wait_backend, sr.cli("serve"), ...
Ports inside the pod are the vLLM SR defaults: router 8899, management API 8080,
gRPC 50051, metrics 9190. Nothing else runs in the pod, so nothing collides.
"""
import json
import os
import re
import signal
import subprocess
import sys
import time
from types import SimpleNamespace

OPT = os.environ.get("VSR_OPT", "/opt/vllm-sr")
ROUTER_BIN = os.path.join(OPT, "bin", "router")
DASHBOARD_BIN = os.path.join(OPT, "bin", "dashboard-backend")
FRONTEND = os.path.join(OPT, "frontend")
SRUN_PYTHON = os.path.join(OPT, "srun-venv", "bin", "python")
MODEL_RUNTIME = os.path.join(OPT, "models", "model-runtime")
TOKENIZERS = os.path.join(OPT, "models", "tokenizers")
IMAGE_ENV = os.path.join(OPT, "image.env")
VLLM_BIN = os.environ.get("VSR_VLLM_BIN", "/usr/local/bin/vllm")
DASHBOARD_PORT = int(os.environ.get("VSR_DASHBOARD_PORT", "9000"))
MGMT_PORT, GRPC_PORT, METRICS_PORT = 8080, 50051, 9190

# The services block the Router needs when it runs outside `vllm-sr serve`
# (`vllm-sr serve` writes the same block into its runtime config).
SERVICES = {
    "management_api": {"bind_address": "127.0.0.1", "port": MGMT_PORT},
    "response_api": {"enabled": True, "store_backend": "memory"},
    "router_replay": {"store_backend": "file"},
    "startup_status": {"store_backend": "file"},
    "observability": {"tracing": {"enabled": False}},
}


def _paths(here):
    default = "/workspace/logs" if os.path.isdir("/workspace") else os.path.join(here, "logs")
    logs = os.environ.get("VSR_LOG_DIR", default)
    state = os.environ.get("VSR_STATE_DIR", os.path.join(logs, "state"))
    os.makedirs(logs, exist_ok=True)
    os.makedirs(state, exist_ok=True)
    return logs, state


def image_env():
    """os.environ, with the ROCm paths the image was BUILT with restored.

    The platform's notebook process injects LD_LIBRARY_PATH/ROCM_PATH/PYTHONPATH for its own
    stock ROCm SDK. vLLM must load the ROCm it was built against, so those three come from
    /opt/vllm-sr/image.env (recorded at build time) and win over whatever was inherited."""
    env = dict(os.environ)
    if os.path.exists(IMAGE_ENV):
        for line in open(IMAGE_ENV):
            k, _, v = line.rstrip("\n").partition("=")
            if k:
                if v:
                    env[k] = v
                else:
                    env.pop(k, None)
    return env


def _alive(pid):
    try:
        os.kill(pid, 0)
        return True
    except (ProcessLookupError, PermissionError, TypeError):
        return False


def _pid(state, name):
    try:
        return int(open(os.path.join(state, f"{name}.pid")).read())
    except (OSError, ValueError):
        return None


def _spawn(state, logs, name, argv, env, cwd=None):
    old = _pid(state, name)
    if old and _alive(old):
        _kill(state, name)
    log = open(os.path.join(logs, f"{name}.log"), "ab")
    p = subprocess.Popen(argv, stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                         env=env, cwd=cwd, start_new_session=True)
    open(os.path.join(state, f"{name}.pid"), "w").write(str(p.pid))
    return p.pid


def _kill(state, name, timeout=30):
    pid = _pid(state, name)
    if not pid or not _alive(pid):
        return False
    try:
        os.killpg(pid, signal.SIGTERM)
    except ProcessLookupError:
        return False
    t0 = time.time()
    while _alive(pid) and time.time() - t0 < timeout:
        time.sleep(0.5)
    if _alive(pid):
        os.killpg(pid, signal.SIGKILL)
    return True


def _tail(logs, name, n=25):
    try:
        return "".join(open(os.path.join(logs, f"{name}.log"), errors="replace").readlines()[-n:])
    except OSError:
        return "(no log)"


def native_config(src, state):
    """Copy a workshop config for in-pod use: backends on 127.0.0.1 and the services block added.

    The repo configs name backends by their Docker network names (qwen35-2b:8001 ...).
    In the pod every backend is a local process, so they become 127.0.0.1:<port>."""
    import yaml
    cfg = yaml.safe_load(open(src))
    text = json.dumps(cfg)
    text = re.sub(r'"qwen35-(?:2b|4b|9b):(\d+)"', r'"127.0.0.1:\1"', text)
    cfg = json.loads(text)
    cfg.setdefault("global", {}).setdefault("services", {})
    for k, v in SERVICES.items():
        cfg["global"]["services"].setdefault(k, v)
    out_dir = os.path.join(state, "configs")
    os.makedirs(out_dir, exist_ok=True)
    dst = os.path.join(out_dir, os.path.basename(src))
    with open(dst, "w") as f:
        yaml.safe_dump(cfg, f, sort_keys=False)
    return dst


def router_env(state):
    sr_state = os.path.join(state, ".vllm-sr")
    runtime = os.path.join(sr_state, "runtime-config.yaml")
    recipes = os.path.join(sr_state, "recipe-store", "vllm-sr")
    os.makedirs(recipes, exist_ok=True)
    env = dict(os.environ)
    env.pop("PYTHONPATH", None)
    env.update({
        "VLLM_SRUN_COMMAND": f"{SRUN_PYTHON} -m vllm_srun.cli",
        "VLLM_SRUN_CACHE_DIR": os.path.join(state, "models", "model-runtime"),
        "VLLM_SR_PLATFORM": "cpu",
        "VLLM_SR_GATEWAY": "standalone",
        "VLLM_SR_CONFIG_BASE_DIR": state,
        "VLLM_SR_STATE_ROOT_DIR": state,
        "VLLM_SR_RUNTIME_CONFIG_PATH": runtime,
        "VLLM_SR_SOURCE_CONFIG_PATH": runtime,
        "VLLM_SR_MANAGEMENT_INTERNAL_LISTENER": "true",
        # Required whenever a state root is set; without it `config apply` of any recipe
        # other than the first fails with RECIPE_STATE_GUARD_ERROR.
        "VLLM_SR_RECIPE_STORE_DIR": recipes,
        "DASHBOARD_PLATFORM": "cpu",
        "ROUTER_CONFIG_PATH": runtime,
        "DASHBOARD_ALLOW_OPEN_BOOTSTRAP": "true",
    })
    return env, runtime


def install(ns):
    """Replace the Docker helpers in the sr_utils namespace `ns` with native ones."""
    here = ns["HERE"]
    logs, state = _paths(here)
    ns["DASHBOARD"] = f"http://localhost:{DASHBOARD_PORT}"
    ns["HF_CACHE"] = os.environ.get("HF_HOME", "/models/hf")
    ns["NATIVE"] = True
    ns["LOG_DIR"], ns["STATE_DIR"] = logs, state
    orig_cli = ns["cli"]

    def start_backend(b, total_bytes=None):
        total_bytes = total_bytes or ns["gpu_memory"]()[0]
        frac = round(b["vram_gib"] * 2**30 / total_bytes, 4)
        env = image_env()
        env.update({"HF_HOME": ns["HF_CACHE"], "HF_HUB_OFFLINE": "1"})
        argv = [VLLM_BIN, "serve", b["model"], "--host", "127.0.0.1", "--port", str(b["port"]),
                "--served-model-name", b["model"],
                "--gpu-memory-utilization", str(frac),
                "--max-model-len", "8192", "--max-num-seqs", "32", *b["extra"]]
        _spawn(state, logs, b["name"], argv, env)
        print(f"started {b['name']:10s} {b['model']:18s} :{b['port']}  "
              f"{b['vram_gib']:4.1f} GiB  (--gpu-memory-utilization {frac})")

    def wait_backend(b, timeout=900):
        import requests
        t0 = time.time()
        while time.time() - t0 < timeout:
            try:
                if requests.get(f"http://localhost:{b['port']}/v1/models", timeout=3).ok:
                    print(f"{b['name']:10s} ready after {time.time() - t0:5.0f} s")
                    return time.time() - t0
            except requests.RequestException:
                pass
            if not _alive(_pid(state, b["name"])):
                raise RuntimeError(f"{b['name']} stopped:\n{_tail(logs, b['name'])}")
            time.sleep(5)
        raise TimeoutError(f"{b['name']} not ready after {timeout} s (log: {logs}/{b['name']}.log)")

    def stop_fleet():
        for b in ns["FLEET"]:
            _kill(state, b["name"])

    def serve(config):
        env, runtime = router_env(state)
        models = os.path.join(state, "models")
        os.makedirs(models, exist_ok=True)
        for name, target in (("model-runtime", MODEL_RUNTIME), ("tokenizers", TOKENIZERS)):
            link = os.path.join(models, name)
            if not os.path.islink(link):
                os.symlink(target, link)
        import shutil
        shutil.copyfile(native_config(config, state), runtime)
        _spawn(state, logs, "router", [ROUTER_BIN, f"-config={runtime}", f"-port={GRPC_PORT}",
               f"-metrics-port={METRICS_PORT}", "-enable-api=true", "-gateway=standalone",
               "-listener-address=127.0.0.1"], env, cwd=state)
        dash_data = os.path.join(state, "dashboard")
        os.makedirs(dash_data, exist_ok=True)
        _spawn(state, logs, "dashboard", [DASHBOARD_BIN, f"-port={DASHBOARD_PORT}",
               f"-static={FRONTEND}", f"-config={runtime}",
               f"-router_api=http://127.0.0.1:{MGMT_PORT}",
               f"-router_metrics=http://127.0.0.1:{METRICS_PORT}/metrics",
               "-envoy=http://127.0.0.1:8899", "-allow-open-bootstrap",
               f"-auth-db={dash_data}/auth.db", f"-config-projection-db={dash_data}/cp.sqlite"],
               env, cwd=dash_data)
        out = (f"Router     : http://localhost:8899 (OpenAI API), management :{MGMT_PORT}\n"
               f"Dashboard  : port {DASHBOARD_PORT} (open it from the workshop page)\n"
               f"Logs       : {logs}/router.log, {logs}/dashboard.log\n")
        return SimpleNamespace(returncode=0, stdout=out, stderr="")

    def status():
        import requests
        lines = []
        for name, url in [*[(b["name"], f"http://localhost:{b['port']}/v1/models") for b in ns["FLEET"]],
                          ("router", "http://localhost:8899/v1/models"),
                          ("dashboard", f"http://localhost:{DASHBOARD_PORT}/")]:
            try:
                code = requests.get(url, timeout=3).status_code
            except requests.RequestException:
                code = "down"
            pid = _pid(state, name)
            lines.append(f"{name:10s} pid {pid or '-':>7}  {'running' if _alive(pid) else 'stopped':8s} HTTP {code}")
        return SimpleNamespace(returncode=0, stdout="\n".join(lines) + "\n", stderr="")

    def cli(*args, timeout=600, check=True):
        args = list(args)
        if args and args[0] == "serve":
            return serve(args[args.index("--config") + 1])
        if args and args[0] == "stop":
            _kill(state, "dashboard")
            _kill(state, "router")
            return SimpleNamespace(returncode=0, stdout="router and dashboard stopped\n", stderr="")
        if args and args[0] == "status":
            return status()
        if "--config" in args:
            i = args.index("--config") + 1
            args[i] = native_config(args[i], state)
        if args[:2] == ["config", "validate"] and "--router-binary" not in args and "--endpoint" not in args:
            args += ["--router-binary", ROUTER_BIN, "--gateway", "standalone"]
        return orig_cli(*args, timeout=timeout, check=check)

    def cascade_escalations(since_s):
        """How far each cascade request climbed, read from the router's own log."""
        from collections import Counter
        from datetime import datetime, timezone
        cutoff = time.time() - since_s - 1
        final, attempts = Counter(), Counter()
        for line in open(os.path.join(logs, "router.log"), errors="replace"):
            if '"looper_execution_completed"' in line and '"escalate"' in line:
                d = json.loads(line)
                ts = datetime.fromisoformat(d["ts"]).replace(tzinfo=timezone.utc).timestamp()
                if ts >= cutoff:
                    final[d.get("selected_model")] += 1
                    attempts[d.get("physical_calls")] += 1
        return final, attempts

    ns.update(start_backend=start_backend, wait_backend=wait_backend, stop_fleet=stop_fleet,
              cli=cli, cascade_escalations=cascade_escalations, native_status=status)
