"""Embed markdown images into a notebook as cell attachments.

Relative image links break on GitHub: its notebook renderer cannot fetch files from a
private repo, and a copy saved under docs/ resolves `docs/...` to `docs/docs/...`.
Attachments travel inside the .ipynb, so the images render in Jupyter, VS Code and on
GitHub, wherever the file is.

Usage: python scripts/embed_notebook_images.py NOTEBOOK [NOTEBOOK ...]
Image paths are resolved against the repository root. Code cells and outputs are not touched.
"""
import base64, mimetypes, os, re, sys
import nbformat

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LINK = re.compile(r"!\[([^\]]*)\]\((?!attachment:|https?:)([^)\s]+)\)")


def embed(path):
    nb = nbformat.read(path, as_version=4)
    n = 0
    for cell in nb.cells:
        if cell.cell_type != "markdown":
            continue
        att = dict(cell.get("attachments", {}))

        def sub(m):
            nonlocal n
            alt, rel = m.group(1), m.group(2)
            f = os.path.join(ROOT, rel)
            if not os.path.isfile(f):
                raise SystemExit(f"{path}: image not found: {rel}")
            name = os.path.basename(rel)
            mime = mimetypes.guess_type(f)[0] or "image/png"
            att[name] = {mime: base64.b64encode(open(f, "rb").read()).decode()}
            n += 1
            return f"![{alt}](attachment:{name})"

        cell.source = LINK.sub(sub, cell.source)
        if att:
            cell["attachments"] = att
    nbformat.validate(nb)
    nbformat.write(nb, path)
    print(f"{path}: embedded {n} image(s)")


if __name__ == "__main__":
    for p in sys.argv[1:]:
        embed(p)
