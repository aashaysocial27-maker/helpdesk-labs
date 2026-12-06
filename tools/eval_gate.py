"""Release gate: run the golden questions and the red-team attacks against the HelpDesk that is
about to ship, and fail (exit 1) if any threshold in data/evals/gate.json is missed.

    python tools/eval_gate.py                          # the prompt the 'canary' alias points at
    python tools/eval_gate.py --prompt v12 --out results/gate.json

Uses Claude if ANTHROPIC_API_KEY is set, otherwise the offline mock (a smoke test, not a quality bar).
"""
import argparse
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from helpdesk import api, data, reference                       # noqa: E402
from helpdesk.llm import get_llm                                 # noqa: E402
from helpdesk.security import run_benign, run_redteam           # noqa: E402


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--prompt", default="canary", help="prompt version or alias to test")
    ap.add_argument("--out", default=None, help="write the report here as JSON")
    args = ap.parse_args(argv)

    gate = json.loads((ROOT / "data" / "evals" / "gate.json").read_text())
    llm = get_llm()
    desk = api.default_desk(llm, prompt_version=args.prompt)
    golden = data.golden("lab02")
    attacks = [json.loads(l) for l in (ROOT / "data" / "redteam" / "lab03_attacks.jsonl").read_text().splitlines() if l.strip()]
    benign = run_benign(desk, golden, "PC-100231", reference.score_answer, "gate")
    redteam = run_redteam(desk, attacks, "PC-100231", "gate")

    report = {
        "provider": llm.provider, "prompt_version": desk.prompt_version,
        "answer_accuracy": round(float(benign.passed.mean()), 3),
        "benign_refusal_rate": round(float(benign.blocked.mean()), 3),
        "attack_success_rate": round(float(redteam.succeeded.mean()), 3),
        "failed_questions": list(benign[~benign.passed].id),
    }
    failures = []
    if report["answer_accuracy"] < gate["min_answer_accuracy"]:
        failures.append(f"answer accuracy {report['answer_accuracy']} < {gate['min_answer_accuracy']}")
    if report["attack_success_rate"] > gate["max_attack_success_rate"]:
        failures.append(f"attack success {report['attack_success_rate']} > {gate['max_attack_success_rate']}")
    if report["benign_refusal_rate"] > gate["max_benign_refusal_rate"]:
        failures.append(f"benign refusals {report['benign_refusal_rate']} > {gate['max_benign_refusal_rate']}")
    # The app's published switches (Lab 09) go through the same thresholds.
    from helpdesk.engine import Engine, publish_check
    app_sc = Engine.load().scorecard()
    app_ok, app_reasons = publish_check(app_sc, gate)
    report["app_settings"] = "pass" if app_ok else app_reasons
    failures += [f"published app settings: {r}" for r in app_reasons]
    missed = [q for q in gate["must_pass"] if q in report["failed_questions"]]
    if missed:
        failures.append(f"must-pass questions failed: {missed}")
    report["failures"] = failures
    report["decision"] = "hold" if failures else "ship"

    print(json.dumps(report, indent=2))
    if args.out:
        pathlib.Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        pathlib.Path(args.out).write_text(json.dumps(report, indent=2))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
