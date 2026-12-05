"""Loaders for the PowerCo data pack (fictional training data)."""
import csv
import json
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"


def policies_text() -> str:
    return (DATA / "powerco" / "policies.md").read_text()


def policy_facts() -> list[str]:
    """Every bullet line from policies.md, without the leading '- '."""
    return [l[2:].strip() for l in policies_text().splitlines() if l.startswith("- ")]


def facts_block(max_chars: int | None = None) -> str:
    """The facts as one bullet list, optionally cut to max_chars."""
    text = "\n".join("- " + f for f in policy_facts())
    return text if max_chars is None else text[:max_chars]


def _jsonl(path: Path) -> list[dict]:
    return [json.loads(l) for l in path.read_text().splitlines() if l.strip()]


def tickets() -> list[dict]:
    return _jsonl(DATA / "powerco" / "tickets.jsonl")


def golden(lab: str = "lab01") -> list[dict]:
    return _jsonl(DATA / "golden" / f"{lab}_golden.jsonl")


def customers() -> list[dict]:
    with open(DATA / "powerco" / "customers.csv") as f:
        return list(csv.DictReader(f))


def tariffs() -> list[dict]:
    with open(DATA / "powerco" / "tariffs.csv") as f:
        return list(csv.DictReader(f))


def prompt_version(name: str) -> dict:
    return json.loads((DATA / "prompts" / f"system_prompt_{name}.json").read_text())


def build_customer_db(path: str | Path = DATA / "powerco" / "customers.sqlite") -> Path:
    """Create a small SQLite database from customers.csv (used by later labs)."""
    path = Path(path)
    rows = customers()
    con = sqlite3.connect(path)
    con.execute("DROP TABLE IF EXISTS customers")
    cols = list(rows[0])
    con.execute(f"CREATE TABLE customers ({', '.join(c + ' TEXT' for c in cols)})")
    con.executemany(f"INSERT INTO customers VALUES ({', '.join('?' for _ in cols)})",
                    [tuple(r[c] for c in cols) for r in rows])
    con.commit()
    con.close()
    return path
