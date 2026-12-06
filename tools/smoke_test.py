"""Smoke test a running HelpDesk API: the checks a deploy runs before it sends traffic to a new copy.

    python tools/smoke_test.py http://localhost:8000 dev-key-123
"""
import sys
import time

import requests


def smoke(base: str, key: str, wait_s: float = 60) -> list[str]:
    deadline = time.time() + wait_s
    while True:                                          # wait for the server to come up
        try:
            if requests.get(f"{base}/healthz", timeout=2).status_code == 200:
                break
        except requests.RequestException:
            pass
        if time.time() > deadline:
            return [f"/healthz did not answer within {wait_s}s"]
        time.sleep(1)
    problems = []
    r = requests.get(f"{base}/readyz", timeout=5)
    if r.status_code != 200:
        problems.append(f"/readyz returned {r.status_code}")
    q = {"question": "How long does a refund take?"}
    if requests.post(f"{base}/v1/ask", json=q, timeout=10).status_code != 401:
        problems.append("a request with no API key was not rejected with 401")
    r = requests.post(f"{base}/v1/ask", json=q, headers={"X-API-Key": key}, timeout=60)
    if r.status_code != 200 or not r.json().get("answer"):
        problems.append(f"/v1/ask returned {r.status_code}: {r.text[:200]}")
    elif not r.headers.get("x-request-id"):
        problems.append("responses carry no x-request-id header")
    return problems


if __name__ == "__main__":
    base = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8000"
    key = sys.argv[2] if len(sys.argv) > 2 else "dev-key-123"
    problems = smoke(base.rstrip("/"), key)
    for p in problems:
        print("FAIL:", p)
    print("smoke test passed" if not problems else f"{len(problems)} problem(s)")
    sys.exit(1 if problems else 0)
