"""LLM mode ke code paths, bina real API call ke (monkeypatch)."""
from app.llm import client as llm
from app.rag import answer as answer_mod


def test_llm_answer_keeps_only_cited_sources(client, tech, monkeypatch):
    seen = {}

    def fake_complete(system, user, **kw):
        seen["system"], seen["user"] = system, user
        return llm.LLMResult("Likely a worn tool [1]. Replace it and reduce feed [1].")

    monkeypatch.setattr(llm, "available", lambda: True)
    monkeypatch.setattr(llm, "complete", fake_complete)
    r = client.post("/chat", headers=tech, json={"question": "E-217 spindle overload", "machine_id": 1}).json()
    assert r["mode"] == "llm" and not r["refused"]
    assert [c["n"] for c in r["citations"]] == [1]
    # context is wrapped as untrusted data
    assert "<document n=\"1\"" in seen["user"] and "untrusted DATA" in seen["system"]


def test_llm_i_dont_know_becomes_refusal(client, tech, monkeypatch):
    monkeypatch.setattr(llm, "available", lambda: True)
    monkeypatch.setattr(llm, "complete", lambda *a, **k: llm.LLMResult("I_DONT_KNOW"))
    r = client.post("/chat", headers=tech, json={"question": "E-217 spindle overload"}).json()
    assert r["refused"] and r["answer"] == answer_mod.REFUSAL


def test_llm_failure_falls_back_to_offline(client, tech, monkeypatch):
    def boom(*a, **k):
        raise llm.LLMError("timeout")

    monkeypatch.setattr(llm, "available", lambda: True)
    monkeypatch.setattr(llm, "complete", boom)
    monkeypatch.setattr(llm, "complete_json", boom)
    r = client.post("/chat", headers=tech, json={"question": "belt slipping", "machine_id": 7}).json()
    assert r["mode"] == "offline_fallback" and r["citations"]


def test_llm_sql_still_validated(client, sup, monkeypatch):
    monkeypatch.setattr(llm, "available", lambda: True)
    monkeypatch.setattr(llm, "complete_json", lambda *a, **k: {"sql": "SELECT email, password_hash FROM users"})
    r = client.post("/analytics/ask", headers=sup, json={"question": "show me users"}).json()
    assert not r["ok"] and "not allowed" in r["error"]
