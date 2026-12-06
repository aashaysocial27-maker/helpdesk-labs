"""Execute every lab notebook top to bottom (used by CI and before each release).

    LLM_PROVIDER=mock python tools/run_notebooks.py
"""
import sys
import time
from pathlib import Path

import nbformat
from nbclient import NotebookClient

ROOT = Path(__file__).resolve().parent.parent
NOTEBOOKS = ["notebooks/00_setup.ipynb"] + [
    str(p.relative_to(ROOT)) for nb in sorted((ROOT / "notebooks").glob("0[1-9]_*.ipynb"))
    for p in (nb, ROOT / "notebooks" / "solutions" / f"{nb.stem}_solution.ipynb")]
if len(sys.argv) > 1:                       # e.g. python tools/run_notebooks.py 03
    NOTEBOOKS = [n for n in NOTEBOOKS if any(f"/{a}_" in n for a in sys.argv[1:])]

failed = 0
for rel in NOTEBOOKS:
    path = ROOT / rel
    nb = nbformat.read(path, as_version=4)
    t0 = time.time()
    try:
        NotebookClient(nb, timeout=600, kernel_name="python3",
                       resources={"metadata": {"path": str(path.parent)}}).execute()
        print(f"PASS {rel} ({time.time() - t0:.1f}s)")
    except Exception as e:  # report and carry on so every notebook is tried
        failed += 1
        print(f"FAIL {rel}: {str(e).splitlines()[-1] if str(e) else e}")
    out = ROOT / "results" / "executed" / path.name
    out.parent.mkdir(parents=True, exist_ok=True)
    nbformat.write(nb, out)
sys.exit(1 if failed else 0)
