"""Hinglish query normalization: unit checks plus end-to-end chat behaviour."""
from app.rag.query_normalize import normalize_query, query_groups


def test_filler_dropped_and_content_expanded():
    norm = normalize_query("spindle bahut garam ho raha hai")
    assert "raha" not in norm and "hai" not in norm
    assert "spindle" in norm and "overheat" in norm


def test_spelling_variants_and_exact_match_first():
    assert "noise" in normalize_query("awaaz")  # awaaz == awaz
    assert "work" in normalize_query("kaam")  # not collapsed into "kam" (low)
    assert "low" in normalize_query("kam")


def test_fault_codes_kept_as_written():
    assert "E-217" in normalize_query("E-217 alarm aa raha hai")


def test_one_group_per_word_and_machine_names_ignored():
    groups = query_groups("press me tel garam")
    assert ["oil"] in groups
    assert len(groups) == 2  # "press" names the machine, "me" is filler


def test_chat_answers_hinglish_question(client, tech):
    r = client.post("/chat", headers=tech, json={"question": "spindle bahut garam hai aur machine ruk gayi",
                                                 "machine_id": 1}).json()
    assert not r["refused"]
    assert "E-101" in r["citations"][0]["section"]
    assert r["answer"].startswith("According to the manual")


def test_chat_still_refuses_off_topic_hinglish(client, tech):
    r = client.post("/chat", headers=tech, json={"question": "canteen me aaj khana kya hai"}).json()
    assert r["refused"] and r["citations"] == []
