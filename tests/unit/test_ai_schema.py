"""AI 输出解析：从推理文本中提取 JSON。"""

import pytest

from backend.ai import schema


def test_extract_skips_stray_braces():
    text = '思考过程里出现 { 符号，不构成 JSON。\n{"schema": "score/v1", "a": 1}'
    assert schema.extract_json_object(text) == {"schema": "score/v1", "a": 1}


def test_extract_strips_code_fence():
    text = '```json\n{"schema": "score/v1"}\n```'
    assert schema.extract_json_object(text)["schema"] == "score/v1"


def test_extract_rejects_prose():
    with pytest.raises(schema.AIParseError) as excinfo:
        schema.extract_json_object("We need produce JSON score/v1. Tempo 100, 16 bars.")
    assert "没有 JSON" in str(excinfo.value)


def test_truncated_json_not_salvaged_from_nested():
    """输出被截断时，不能把内层 settings 片段当成乐谱返回。"""
    text = '{"schema":"score/v1","settings":{"tempo":100,"bars":16},"tracks":[{"id":"t1"'
    with pytest.raises(schema.AIParseError):
        schema.extract_json_object(text)
