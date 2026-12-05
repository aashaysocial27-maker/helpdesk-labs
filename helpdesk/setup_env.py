"""Environment helpers shared by every notebook."""
import os
import sys


def in_colab() -> bool:
    return "google.colab" in sys.modules


def load_keys(names=("ANTHROPIC_API_KEY",)) -> dict:
    """Copy keys from Colab Secrets into environment variables.

    Returns {name: True/False} so the notebook can say what it found.
    Never prints the key itself.
    """
    found = {}
    for name in names:
        if os.environ.get(name):
            found[name] = True
            continue
        if in_colab():
            try:
                from google.colab import userdata  # type: ignore
                value = userdata.get(name)
                if value:
                    os.environ[name] = value
            except Exception:
                pass  # secret missing or notebook access not granted
        found[name] = bool(os.environ.get(name))
    return found
