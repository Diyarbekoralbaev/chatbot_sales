from app.functions.ai_handler import extract_first_json_object, parse_umari_llm_json


def test_extract_first_json_object_plain():
    s = '{"answer":"hi","change_to_status_id":null}'
    assert extract_first_json_object(s) == s


def test_extract_first_json_object_code_fence():
    s = """```json
{"answer":"hi","change_to_status_id":"83496050"}
```"""
    assert extract_first_json_object(s) == '{"answer":"hi","change_to_status_id":"83496050"}'


def test_parse_umari_llm_json_normalizes_typos():
    s = '{"answser":"ok","change_to_status":"83356002"}'
    obj = parse_umari_llm_json(s)
    assert obj == {"answer": "ok", "change_to_status_id": "83356002"}


def test_parse_umari_llm_json_returns_none_on_garbage():
    assert parse_umari_llm_json("hello") is None

