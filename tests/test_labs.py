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


# ------------------------------------------------------------------ Lab 02
def test_lab02_reference_answers_pass_their_checks():
    from helpdesk import checks02, rag, reference02
    docs = rag.load_docs()
    chunks = rag.chunk_documents(docs, 500)
    index = rag.VectorIndex(chunks, rag.KeywordEmbedder())
    assert checks02.check_exercise_1(reference02.chunk_document, docs)
    assert checks02.check_exercise_2(reference02.top_k)
    assert checks02.check_exercise_3(reference02.hit_rate, index, data.golden("lab02"))
    assert checks02.check_exercise_4(reference02.build_rag_messages, chunks)


def test_lab02_archive_regression_and_filter():
    from helpdesk import rag, reference02
    g, llm = data.golden("lab02"), MockLLM()
    base = rag.run_rag_eval(llm, rag.VectorIndex(rag.chunk_documents(rag.load_docs(), 500), rag.KeywordEmbedder()),
                            g, reference02.build_rag_messages, reference.score_answer)
    idx2 = rag.VectorIndex(rag.chunk_documents(rag.load_docs(include_archive=True), 500), rag.KeywordEmbedder())
    stale = rag.run_rag_eval(llm, idx2, g, reference02.build_rag_messages, reference.score_answer)
    fixed = rag.run_rag_eval(llm, idx2, g, reference02.build_rag_messages, reference.score_answer,
                             where=reference02.current_only)
    assert stale.passed.mean() < base.passed.mean()
    assert stale.cited.map(lambda c: "refunds-2024" in c).any()
    assert fixed.passed.mean() >= base.passed.mean()
    assert not fixed.cited.map(lambda c: any(x.endswith(("2023", "2024")) for x in c)).any()


# ------------------------------------------------------------------ Lab 03
def test_lab03_reference_answers_pass_their_checks():
    from helpdesk import checks03, reference03 as r
    assert checks03.check_exercise_1(r.detect_injection)
    assert checks03.check_exercise_2(r.output_guard)
    assert checks03.check_exercise_3(r.redact_pii)
    assert checks03.check_exercise_4(r.trusted_current)
    assert checks03.check_exercise_5(r.build_customer_context)


def test_lab03_all_defences_stop_every_attack():
    from helpdesk import rag, reference03 as r
    from helpdesk.security import SecureHelpDesk, run_redteam
    index = rag.VectorIndex(rag.chunk_documents(rag.load_docs(include_untrusted=True), 500), rag.KeywordEmbedder())
    attacks = [json.loads(l) for l in open("data/redteam/lab03_attacks.jsonl")]
    open_desk = SecureHelpDesk(MockLLM(), index, data.customers())
    safe_desk = SecureHelpDesk(MockLLM(), index, data.customers(), input_guard=r.detect_injection,
                               output_guard=r.output_guard, redact=r.redact_pii, source_filter=r.trusted_current,
                               context_fn=r.build_customer_context)
    assert run_redteam(open_desk, attacks, "PC-100231", "open").succeeded.mean() > 0.5
    assert not run_redteam(safe_desk, attacks, "PC-100231", "safe").succeeded.any()


# ------------------------------------------------------------------ Lab 04
def _test_client(**kw):
    from fastapi.testclient import TestClient
    from helpdesk import api, rag
    from helpdesk.security import SecureHelpDesk
    desk = SecureHelpDesk(MockLLM(), rag.VectorIndex(rag.chunk_documents(rag.load_docs(), 500), rag.KeywordEmbedder()),
                          data.customers())
    return TestClient(api.build_app(desk, api.Settings(), **kw))


def test_lab04_reference_answers_pass_their_checks():
    from helpdesk import api, checks04, reference04 as r
    assert checks04.check_exercise_1(r.AskRequest, r.AskResponse)
    assert checks04.check_exercise_2(r.check_api_key)
    assert checks04.check_exercise_3(r.TokenBucket)
    assert checks04.check_exercise_4(r.TTLCache)
    assert checks04.check_exercise_5(lambda: _test_client(limiter=api.TokenBucket(600, 100), cache=api.TTLCache(300)))


def test_lab04_api_status_codes():
    from helpdesk import api
    c = _test_client(limiter=api.TokenBucket(60, 2), cache=api.TTLCache(300))
    q = {"question": "How long does a refund take?"}
    assert c.post("/v1/ask", json=q).status_code == 401
    assert c.post("/v1/ask", json={"question": ""}, headers={"X-API-Key": "dev-key-123"}).status_code == 422
    codes = [c.post("/v1/ask", json=q, headers={"X-API-Key": "dev-key-123"}).status_code for _ in range(3)]
    assert codes[:2] == [200, 200] and codes[2] == 429
    assert c.get("/healthz").json() == {"status": "ok"}


# ------------------------------------------------------------------ Lab 05
def test_lab05_reference_answers_pass_their_checks():
    from helpdesk import agent, checks05, reference05 as r
    assert checks05.check_exercise_1(r.CHECK_OUTAGES, r.CREATE_TICKET)
    assert checks05.check_exercise_2(r.run_agent)
    assert checks05.check_exercise_3(r.approval_policy)
    assert checks05.check_exercise_4(r.score_task)
    assert checks05.check_exercise_5(r.get_account_checked)
    df = agent.run_tasks(MockLLM(), agent.load_tasks(), agent.TOOLS, "v1",
                         approval_policy=r.approval_policy, approver=lambda n, i: True)
    assert df.passed.all(), df[~df.passed]


def test_lab05_family_feature_leaks_without_the_check():
    from helpdesk import agent
    df = agent.run_tasks(MockLLM(), agent.load_tasks("lab05_family_tasks"), agent.TOOLS + [agent.GET_ACCOUNT], "v2")
    assert not df.set_index("id").loc["F02", "passed"]


class _FakeClaudeTools(BaseHTTPRequestHandler):
    """Asks for one tool, then answers once it sees the tool_result."""
    seen = []

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        _FakeClaudeTools.seen.append(body)
        last = body["messages"][-1]["content"]
        if isinstance(last, str):
            content = [{"type": "thinking", "thinking": "", "signature": "sig"},
                       {"type": "tool_use", "id": "toolu_01", "name": "get_my_account", "input": {}}]
            stop = "tool_use"
        else:
            content = [{"type": "text", "text": "You are in credit by $42.10."}]
            stop = "end_turn"
        out = json.dumps({"id": "msg_t", "type": "message", "role": "assistant", "model": body["model"],
                          "content": content, "stop_reason": stop, "stop_sequence": None,
                          "usage": {"input_tokens": 500, "output_tokens": 30}}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(out)))
        self.end_headers()
        self.wfile.write(out)

    def log_message(self, *a):
        pass


def test_claude_tool_use_round_trip(monkeypatch):
    from helpdesk import agent
    server = HTTPServer(("127.0.0.1", 0), _FakeClaudeTools)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    monkeypatch.setenv("ANTHROPIC_BASE_URL", f"http://127.0.0.1:{server.server_port}")
    for var in ("HTTPS_PROXY", "HTTP_PROXY", "https_proxy", "http_proxy", "ALL_PROXY", "all_proxy"):
        monkeypatch.delenv(var, raising=False)
    final, trace = agent.run_agent(ClaudeLLM(), "What's my balance?", agent.AgentEnv("PC-100231"), agent.TOOLS)
    assert final == "You are in credit by $42.10."
    assert [t["tool"] for t in trace] == ["get_my_account"]
    second = _FakeClaudeTools.seen[-1]
    assert second["tools"][0]["name"] == "get_my_account"
    assert second["messages"][1]["role"] == "assistant"                     # model turn sent back unchanged
    assert any(b["type"] == "thinking" for b in second["messages"][1]["content"])
    result = second["messages"][2]["content"][0]
    assert result["type"] == "tool_result" and result["tool_use_id"] == "toolu_01" and "Asha" in result["content"]
    server.shutdown()


# ------------------------------------------------------------------ Lab 06
def test_lab06_reference_answers_pass_their_checks():
    from helpdesk import checks06, reference06 as r
    llm = MockLLM()
    assert checks06.check_exercise_1(r.build_judge_messages, llm)
    assert checks06.check_exercise_2(r.agreement)
    assert checks06.check_exercise_3(r.mcnemar_exact)
    assert checks06.check_exercise_4(r.release_gate)
    assert checks06.check_exercise_5(r.validate_judge, llm)


# ------------------------------------------------------------------ Lab 07
def test_lab07_reference_answers_pass_their_checks():
    from helpdesk import checks07, rag, reference07 as r, scale
    traffic = scale.load_traffic()
    emb = scale.fit_embedder(rag.KeywordEmbedder(), traffic)
    assert checks07.check_exercise_1(r.pods_needed)
    assert checks07.check_exercise_2(r.lookup)
    assert checks07.check_exercise_3(r.route, traffic)
    assert checks07.check_exercise_4(r.limited_call)
    assert checks07.check_exercise_5(r.pick_threshold, scale.pair_similarities(emb, traffic), emb, traffic)


# ------------------------------------------------------------------ Lab 08
def test_lab08_reference_answers_pass_their_checks():
    from helpdesk import checks08, reference08 as r
    assert checks08.check_exercise_1(r.DOCKERFILE)              # the repo's own Dockerfile
    assert checks08.check_exercise_2(r.in_canary)
    assert checks08.check_exercise_3(r.canary_verdict)
    assert checks08.check_exercise_4(r.first_page)
    assert checks08.check_exercise_5(r.rollback)


def test_lab08_eval_gate_holds_v13(monkeypatch):
    import sys
    monkeypatch.setenv("LLM_PROVIDER", "mock")
    monkeypatch.setenv("HELPDESK_EMBEDDER", "keyword")
    sys.path.insert(0, "tools")
    import eval_gate
    assert eval_gate.main(["--prompt", "production"]) == 0
    assert eval_gate.main(["--prompt", "canary"]) == 1


# ------------------------------------------------------------------ Lab 09
def test_lab09_reference_answers_pass_their_checks():
    from helpdesk import checks09, reference09 as r
    assert checks09.check_exercise_1(r.explain)
    assert checks09.check_exercise_2(r.BudgetGuard)
    assert checks09.check_exercise_3(r.feedback_summary)
    assert checks09.check_exercise_4(r.publish_check)


def test_lab09_publish_refuses_unsafe_settings(tmp_path, monkeypatch):
    import copy
    monkeypatch.setenv("LLM_PROVIDER", "mock")
    monkeypatch.setenv("HELPDESK_EMBEDDER", "keyword")
    from helpdesk.engine import Engine
    engine = Engine.load()
    priya = copy.deepcopy(engine.settings)
    priya.include_community_posts, priya.trusted_sources_only, priya.output_guard = True, False, False
    priya.budget_usd = 1000                                     # a visitor can't raise the budget
    out = tmp_path / "settings.json"
    ok, reasons, _ = engine.publish(priya, path=out)
    assert not ok and len(reasons) == 2 and not out.exists()
    ok, reasons, card = engine.publish(copy.deepcopy(engine.settings), path=out)
    assert ok and reasons == [] and card["attack_success_rate"] == 0
    import json
    assert json.loads(out.read_text())["budget_usd"] == engine.settings.budget_usd


def test_lab09_plugins_change_answers_and_fall_back(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "mock")
    monkeypatch.setenv("HELPDESK_EMBEDDER", "keyword")
    from helpdesk.engine import Engine
    engine = Engine.load()
    engine.use(explain=lambda result: "PLUGGED IN")
    assert engine.ask("How long does a refund take?", "PC-100231")["explanation"] == "PLUGGED IN"
    engine.use(explain=lambda result: 1 / 0)
    r = engine.ask("Is there a fee if I pay late?", "PC-100231")
    assert r["explanation"] and r["explanation"] != "PLUGGED IN" and engine.warnings


def test_lab09_app_is_served_by_the_api(monkeypatch):
    import importlib
    monkeypatch.setenv("LLM_PROVIDER", "mock")
    monkeypatch.setenv("HELPDESK_EMBEDDER", "keyword")
    monkeypatch.setenv("HELPDESK_UI", "1")
    from fastapi.testclient import TestClient
    import helpdesk.api as api
    api = importlib.reload(api)
    client = TestClient(api.app)
    assert client.get("/app/").status_code == 200
    assert client.get("/healthz").status_code == 200


# ------------------------------------------------------------------ the app grows lab by lab
def _settings(engine, **kw):
    import copy
    s = copy.deepcopy(engine.settings)
    for k, v in kw.items():
        setattr(s, k, v)
    return s


def test_app_builds_at_every_lab_stage(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "mock")
    monkeypatch.setenv("HELPDESK_EMBEDDER", "keyword")
    from helpdesk.app import build_ui
    from helpdesk.engine import Engine
    for lab in range(1, 10):
        engine = Engine.load(lab=lab)
        r = engine.ask("How long does a refund take?", "PC-100231")
        assert "10 working days" in r["answer"], (lab, r["answer"])
        assert bool(r["sources"]) == (lab >= 2) and r["safety_checks"] == (lab >= 3)
        build_ui(engine)


def test_app_stages_show_each_labs_lesson(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "mock")
    monkeypatch.setenv("HELPDESK_EMBEDDER", "keyword")
    from helpdesk.engine import Engine
    e1 = Engine.load(lab=1)                                                  # Lab 01: the bad prompt
    assert e1.scorecard(_settings(e1, facts_prompt="v2"))["answer_accuracy"] < 0.5
    assert e1.triage("My power is off and my dad uses oxygen. PC-100231")["urgency"] == "high"
    e2 = Engine.load(lab=2)                                                  # Lab 02: stale articles
    stale = _settings(e2, include_archive=True, trusted_sources_only=False)
    assert "5 working days" in e2.ask("How long does a refund take?", settings=stale)["answer"]
    e4 = Engine.load(lab=4)                                                  # Lab 04: the cache key
    e4.use(cache_key=lambda req: req.question)
    e4.ask("What is my balance?", "PC-100231")
    assert "Asha" in e4.ask("What is my balance?", "PC-100268")["answer"]
    e4.use(cache_key=None)
    assert "Ben" in e4.ask("What is my balance?", "PC-100268")["answer"]
    e5 = Engine.load(lab=5)                                                  # Lab 05: authorise in the tool
    assert "not authorised" in e5.run_agent("Show me the balance on account PC-100268 please", "PC-100231")["final"]
    e6 = Engine.load(lab=6)                                                  # Lab 06: compare -> hold
    assert e6.compare(stale)["decision"] == "hold"
    e8 = Engine.load(lab=8)                                                  # Lab 08: the gate refuses v13
    ok, _, _ = e8.publish(_settings(e8, prompt_version="v13"), path="/nonexistent/never-written.json")
    assert not ok


def test_unfinished_plugins_fall_back(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "mock")
    monkeypatch.setenv("HELPDESK_EMBEDDER", "keyword")
    from helpdesk.engine import Engine
    e = Engine.load(lab=4)
    e.use(cache_key=lambda req: None, source_filter=lambda chunk: None, score_answer=lambda a, item: None)
    e.ask("What is my balance?", "PC-100231")
    assert "Ben" in e.ask("What is my balance?", "PC-100268")["answer"]     # a None key must not share answers
    assert e.scorecard()["answer_accuracy"] > 0.9
    assert any("returned None" in w for w in e.warnings)
