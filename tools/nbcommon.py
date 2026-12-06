"""Shared pieces for the notebook sources."""

REPO_URL = "https://github.com/aashaysocial27-maker/helpdesk-labs.git"

SETUP = f'''# Setup: run this cell first. It finds (or downloads) the course repo.
import os, sys, subprocess, pathlib

REPO_URL = "{REPO_URL}"   # instructors: change this once, when you publish the repo

def _find_root():
    here = pathlib.Path.cwd()
    for p in [here, *here.parents]:
        if (p / "helpdesk" / "__init__.py").exists():
            return p

ROOT = _find_root()
if ROOT is None:                                   # e.g. opened in Colab straight from GitHub
    target = pathlib.Path("/content/helpdesk-labs")
    if not target.exists():
        subprocess.run(["git", "clone", "--depth", "1", REPO_URL, str(target)], check=True)
    ROOT = target
os.chdir(ROOT)
sys.path.insert(0, str(ROOT))
if "google.colab" in sys.modules:
    subprocess.run([sys.executable, "-m", "pip", "install", "-q", "-r", "requirements.txt"], check=True)

from helpdesk.setup_env import load_keys
keys = load_keys()
print("Repo:", ROOT)
print("Claude API key found:", keys["ANTHROPIC_API_KEY"])'''

PICK_LLM = '''from helpdesk.llm import get_llm

# "auto" uses Claude if a key was found, else a local Ollama model if one is running,
# else the offline mock. You can force one: get_llm("claude"), get_llm("ollama"), get_llm("mock").
llm = get_llm("auto")
print("Using:", llm)
if llm.provider == "mock":
    print("The mock is not a real model: it lets every cell run with no key, but its answers and "
          "scores are not real model quality. Add a Claude key, or start Ollama, for real results.")'''


def md(text):
    return ("md", text.strip("\n"))


def code(solution, student=None):
    return ("code", solution.strip("\n"), None if student is None else student.strip("\n"))


