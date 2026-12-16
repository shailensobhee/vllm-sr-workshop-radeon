"""Copy the notebook's text into the executed copy, keeping the executed outputs.

Use after a change to build_notebook.py that touches only markdown (cells may be added,
removed or reordered, as long as the code cells and their order are unchanged).
Run from the workshop folder: .venv/bin/python scripts/sync_executed.py
"""
import glob
import nbformat as nbf

src = nbf.read("agent_routing_workshop.ipynb", 4)
for path in glob.glob("docs/agent_routing_workshop-executed-*.ipynb"):
    ex = nbf.read(path, 4)
    done = [c for c in ex.cells if c.cell_type == "code"]
    new = [c for c in src.cells if c.cell_type == "code"]
    assert [c.source for c in done] == [c.source for c in new], f"code cells differ in {path}: re-execute instead"
    outputs = iter(done)
    cells = []
    for c in src.cells:
        cells.append(next(outputs) if c.cell_type == "code" else c)
    ex.cells = cells
    nbf.write(ex, path)
    print(f"synced {path}: {len(cells)} cells")
