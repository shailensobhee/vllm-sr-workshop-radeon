#!/usr/bin/env python3
"""Make the vLLM SR Dashboard (v0.5.0 frontend) work behind the platform's /app/<pod>/ proxy.

The Dashboard is a React app that assumes it is served at "/". The notebook platform publishes
port 9000 at https://<host>/app/<pod>/ and strips that prefix before it reaches the backend, so
every absolute URL the browser builds has to carry the prefix. Three edits, all no-ops when the
page is NOT under /app/<pod>/ (the shim only acts when the path starts with /app/<name>):

  1. BrowserRouter gets basename=window.__VSR_BASE, so /app/<pod>/dashboard matches /dashboard.
  2. Vite's chunk resolver prefixes lazy-loaded chunks with window.__VSR_BASE.
  3. An inline shim in index.html sets window.__VSR_BASE and prefixes fetch(), <link href>,
     <script src> and setAttribute(href|src) for absolute paths.

Same approach as the vllm-sr-agent workshop image (start-platform.sh), re-anchored for the
v0.5.0 bundle, whose minified names differ. Fails loudly if an anchor is missing, so a new
Dashboard release cannot ship a silently unpatched frontend.
"""
import glob
import os
import re
import sys

frontend = sys.argv[1]
assets = os.path.join(frontend, "assets")
MARK = "__vsr_subpath_shim"


def die(msg):
    sys.exit(f"patch-dashboard: {msg}")


html_path = os.path.join(frontend, "index.html")
html = open(html_path).read()
if MARK in html:
    print("already patched")
    sys.exit(0)

# 1. BrowserRouter basename. The root render is (0,X.jsx)(R,{children:(0,X.jsxs)(S,{children:[
#    (0,X.jsx)(T,{path:`/login` ... where R is react-router-dom's BrowserRouter.
pat = re.compile(r"\(0,([A-Za-z_$]+)\.jsx\)\(([A-Za-z_$]+),\{children:(\(0,\1\.jsxs\)\([A-Za-z_$]+,\{children:\[\(0,\1\.jsx\)\([A-Za-z_$]+,\{path:`/login`)")
hits = 0
for js_path in glob.glob(os.path.join(assets, "index-*.js")):
    js = open(js_path).read()
    new, n = pat.subn(r'(0,\1.jsx)(\2,{basename:window.__VSR_BASE||"/",children:\3', js, count=1)
    if n:
        open(js_path, "w").write(new)
        hits += n
        print(f"patch-1 basename        -> {os.path.basename(js_path)}")
if hits != 1:
    die(f"BrowserRouter anchor matched {hits} times (want 1)")

# 2. Vite chunk resolver.
old = "p=function(e){return`/`+e}"
newr = "p=function(e){return(window.__VSR_BASE||``)+`/`+e}"
hits = 0
for js_path in glob.glob(os.path.join(assets, "*.js")):
    js = open(js_path).read()
    if old in js:
        open(js_path, "w").write(js.replace(old, newr, 1))
        hits += 1
        print(f"patch-2 chunk resolver  -> {os.path.basename(js_path)}")
if hits != 1:
    die(f"chunk resolver anchor matched {hits} times (want 1)")

# 3. Relative asset refs + the runtime shim.
html = html.replace('href="/', 'href="./').replace('src="/', 'src="./')
shim = """<script data-id="__vsr_subpath_shim">
(function(){
  var m=location.pathname.match(/^\\/app\\/[^\\/]+/);
  if(!m)return;
  var base=m[0];
  window.__VSR_BASE=base;
  function needs(u){return typeof u==="string"&&u.charAt(0)==="/"&&u.charAt(1)!=="/"&&u.indexOf(base+"/")!==0&&u!==base;}
  var F=window.fetch;
  window.fetch=function(i,o){if(needs(i))i=base+i;return F.call(this,i,o);};
  var XO=XMLHttpRequest.prototype.open;
  XMLHttpRequest.prototype.open=function(meth,u){if(needs(u))arguments[1]=base+u;return XO.apply(this,arguments);};
  function patchSetter(proto,attr){
    var d=Object.getOwnPropertyDescriptor(proto,attr);
    if(!d||!d.set)return;
    Object.defineProperty(proto,attr,{set:function(v){if(needs(v))v=base+v;d.set.call(this,v);},
      get:d.get,enumerable:d.enumerable,configurable:true});
  }
  patchSetter(HTMLLinkElement.prototype,"href");
  patchSetter(HTMLScriptElement.prototype,"src");
  patchSetter(HTMLAnchorElement.prototype,"href");
  var origSet=Element.prototype.setAttribute;
  Element.prototype.setAttribute=function(name,val){
    if((name==="href"||name==="src")&&needs(val))val=base+val;
    return origSet.call(this,name,val);
  };
})();
</script>
"""
if '<script type="module"' not in html:
    die("no module script tag in index.html")
html = html.replace('<script type="module"', shim + '<script type="module"', 1)
open(html_path, "w").write(html)
print("patch-3 shim            -> index.html")
