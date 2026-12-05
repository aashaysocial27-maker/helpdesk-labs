"""Execute every lab notebook top to bottom (used by CI and before each release).

    LLM_PROVIDER=mock python tools/run_notebooks.py
"""
import sys
import time
from pathlib import Path

import nbformat
from nbclient import NotebookClient

ROOT = Path(__file__).resolve().parent.parent
NOTEBOOKS = ["notebooks/00_setup.ipynb", "notebooks/01_ask_powerco.ipynb",
             "notebooks/solutions/01_ask_powerco_solution.ipynb",
             "notebooks/02_policy_qa_rag.ipynb",
             "notebooks/solutions/02_policy_qa_rag_solution.ipynb"]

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
