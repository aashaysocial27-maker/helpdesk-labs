"""Fast tests for the course package. Run: pytest -q"""
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

from helpdesk import checks, data, evals, reference
from helpdesk.llm import ClaudeLLM, MockLLM, get_llm


def test_data_pack_loads():
    assert len(data.policy_facts()) >= 30
    assert len(data.tickets()) == 30
    assert len(data.golden()) == 25
    assert data.customers()[0]["first_name"] == "Asha"


def test_reference_answers_pass_their_checks():
    facts = data.facts_block()
    assert checks.check_exercise_1(reference.build_system_prompt, facts, MockLLM())
    assert checks.check_exercise_2(reference.estimate_cost)
    assert checks.check_exercise_3(reference.TRIAGE_SCHEMA, data.tickets())
    assert checks.check_exercise_4(reference.score_answer)


def test_prompt_v2_regression_is_caught():
    llm, g = MockLLM(), data.golden()
    v1 = evals.run_eval(llm, reference.build_system_prompt(data.facts_block()), g, reference.score_answer, "v1")
    cfg = data.prompt_version("v2")
    v2 = evals.run_eval(llm, cfg["template"].format(facts=data.facts_block(cfg["max_fact_chars"])),
                        g, reference.score_answer, "v2")
    assert v2.passed.mean() < v1.passed.mean() - 0.3
    assert v2[v2.category == "refunds"].answer.str.contains("5 working days").all()


def test_auto_provider_without_key_is_mock(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("LLM_PROVIDER", raising=False)
    monkeypatch.setattr("helpdesk.llm.ollama_running", lambda *a, **k: False)
    assert get_llm().provider == "mock"


class _FakeClaude(BaseHTTPRequestHandler):
    """Answers like the Messages API, so the Claude code path is tested without a key."""
    seen = []

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        _FakeClaude.seen.append(body)
        text = json.dumps({"intent": "refund", "urgency": "low", "needs_human": False, "account_id": None}) \
            if "format" in body.get("output_config", {}) else "Up to 10 working days."
        reply = {"id": "msg_test", "type": "message", "role": "assistant", "model": body["model"],
                 "content": [{"type": "thinking", "thinking": "", "signature": "sig"},
                             {"type": "text", "text": text}],
                 "stop_reason": "end_turn", "stop_sequence": None,
                 "usage": {"input_tokens": 800, "output_tokens": 60}}
        out = json.dumps(reply).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(out)))
        self.end_headers()
        self.wfile.write(out)

    def log_message(self, *a):
        pass


def test_claude_provider_request_and_parsing(monkeypatch):
    server = HTTPServer(("127.0.0.1", 0), _FakeClaude)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    monkeypatch.setenv("ANTHROPIC_BASE_URL", f"http://127.0.0.1:{server.server_port}")
    for var in ("HTTPS_PROXY", "HTTP_PROXY", "https_proxy", "http_proxy", "ALL_PROXY", "all_proxy"):
        monkeypatch.delenv(var, raising=False)
    llm = ClaudeLLM()
    r = llm.ask("How long does a refund take?", system="facts")
    assert r.text == "Up to 10 working days."            # thinking block skipped
    assert (r.input_tokens, r.output_tokens) == (800, 60)
    assert abs(r.cost_usd - (800 * 4 + 60 * 20) / 1e6) < 1e-12
    sent = _FakeClaude.seen[-1]
    assert sent["model"] == "claude-opus-5-5" and sent["system"] == "facts"
    assert sent["output_config"] == {"effort": "low"} and "temperature" not in sent
    r = llm.chat([{"role": "user", "content": "refund please"}], json_schema=reference.TRIAGE_SCHEMA)
    assert r.data["intent"] == "refund"
    assert _FakeClaude.seen[-1]["output_config"]["format"]["type"] == "json_schema"
    server.shutdown()
