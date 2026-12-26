"""AI 接口（无 Key 降级路径）。"""


def test_status(client, user_headers):
    data = client.get("/api/v1/ai/status", headers=user_headers).get_json()["data"]
    assert data["provider"] in {"none", "openai", "deepseek", "custom"}
    assert "quota" not in data
    assert "流行" in data["styles"]
    assert isinstance(data["instruments"], list)


def test_compose_degraded(client, user_headers):
    response = client.post(
        "/api/v1/ai/compose",
        json={
            "prompt": "轻快的钢琴小品",
            "style": "流行",
            "key": "C",
            "tempo": 100,
            "bars": 8,
            "instruments": ["keys_piano_grand", "bowed_strings_ensemble"],
        },
        headers=user_headers,
    )
    assert response.status_code == 200
    data = response.get_json()["data"]
    assert data["meta"]["degraded"] is True
    assert data["score"]["schema"] == "score/v1"
    assert len(data["score"]["tracks"]) >= 2


def test_compose_requires_prompt(client, user_headers):
    response = client.post("/api/v1/ai/compose", json={"prompt": ""}, headers=user_headers)
    assert response.status_code == 400


def test_compose_bad_style(client, user_headers):
    response = client.post(
        "/api/v1/ai/compose", json={"prompt": "test", "style": "不存在"}, headers=user_headers
    )
    assert response.status_code == 400


def test_variation(client, user_headers):
    project = client.post("/api/v1/projects", json={"title": "变奏源"}, headers=user_headers).get_json()["data"]["project"]
    detail = client.get(f"/api/v1/projects/{project['id']}", headers=user_headers).get_json()["data"]["project"]
    score = detail["score"]
    score["settings"]["bars"] = 4
    score["tracks"][0]["notes"] = [
        {"pitch": "C4", "start": 0, "duration": 1, "velocity": 96},
        {"pitch": "D4", "start": 1, "duration": 1, "velocity": 96},
    ]
    client.put(
        f"/api/v1/projects/{project['id']}",
        json={"version": detail["version"], "score": score},
        headers=user_headers,
    )
    response = client.post(
        "/api/v1/ai/variation",
        json={"project_id": project["id"], "scope": "melody", "strength": 0.4},
        headers=user_headers,
    )
    assert response.status_code == 200
    data = response.get_json()["data"]
    assert data["score"]["settings"]["bars"] == 4


def test_harmonize(client, user_headers):
    project = client.post("/api/v1/projects", json={"title": "和声源"}, headers=user_headers).get_json()["data"]["project"]
    response = client.post(
        "/api/v1/ai/harmonize",
        json={"project_id": project["id"], "style": "古典"},
        headers=user_headers,
    )
    assert response.status_code == 200
    assert len(response.get_json()["data"]["score"]["tracks"]) >= 2


def test_history(client, user_headers):
    data = client.get("/api/v1/ai/history", headers=user_headers).get_json()["data"]
    assert data["total"] >= 1
    assert "prompt" in data["items"][0]


def test_chat_requires_project(client, user_headers):
    """AI 对话必须先有项目。"""
    response = client.post(
        "/api/v1/ai/chat",
        json={"messages": [{"role": "user", "content": "写一首钢琴曲"}]},
        headers=user_headers,
    )
    assert response.status_code == 400
    assert response.get_json()["code"] == 40003


def test_chat_history_requires_owned_project(client, user_headers):
    response = client.get("/api/v1/ai/chat/history?project_id=99999", headers=user_headers)
    assert response.status_code >= 400


def test_delete_project_returns_json_body(client, user_headers):
    """删除项目返回 JSON，前端不再因空响应提示“服务端返回异常”。"""
    created = client.post(
        "/api/v1/projects", json={"title": "待删除"}, headers=user_headers
    ).get_json()["data"]["project"]
    response = client.delete(f"/api/v1/projects/{created['id']}", headers=user_headers)
    assert response.status_code == 200
    assert response.get_json()["data"]["deleted"] is True


def test_parse_failure_returns_raw(client, user_headers, monkeypatch):
    """解析失败时把模型原文放进错误 details，供前端展示。"""
    from backend.ai import composer, provider

    prose = "抱歉，我不能直接输出 JSON，但这段音乐应该是轻快的。"

    def fake_chat(config, messages, temperature=0.8, max_tokens=None):
        return prose, {"tokens_in": 1, "tokens_out": 2, "model": "deepseek-chat"}

    def fake_config():
        return provider.ProviderConfig(
            provider="deepseek",
            base_url="https://api.deepseek.com/v1",
            api_key="sk-test",
            model="deepseek-chat",
        )

    monkeypatch.setattr(composer, "chat_json", fake_chat)
    monkeypatch.setattr("backend.services.settings_service.ai_config", fake_config)
    monkeypatch.setattr("backend.services.settings_service.ai_auto_fallback", lambda: False)

    response = client.post(
        "/api/v1/ai/compose", json={"prompt": "轻快钢琴", "style": "流行"}, headers=user_headers
    )
    assert response.status_code == 502
    body = response.get_json()
    assert body["code"] == 50201
    assert body["details"]["raw"] == prose
    assert body["details"]["kind"] == "parse"


def test_truncated_output_hint(client, user_headers, monkeypatch):
    """finish_reason=length 时提示被截断，而不是笼统的解析失败。"""
    from backend.ai import composer, provider

    def fake_chat(config, messages, temperature=0.8, max_tokens=None):
        return "We need produce JSON score/v1. 1", {
            "tokens_in": 1,
            "tokens_out": 2,
            "model": "deepseek-chat",
            "finish_reason": "length",
        }

    def fake_config():
        return provider.ProviderConfig(
            provider="deepseek",
            base_url="https://api.deepseek.com/v1",
            api_key="sk-test",
            model="deepseek-chat",
        )

    monkeypatch.setattr(composer, "chat_json", fake_chat)
    monkeypatch.setattr("backend.services.settings_service.ai_config", fake_config)
    monkeypatch.setattr("backend.services.settings_service.ai_auto_fallback", lambda: False)

    response = client.post(
        "/api/v1/ai/compose", json={"prompt": "密集钢琴", "style": "流行"}, headers=user_headers
    )
    assert response.status_code == 502
    assert "截断" in response.get_json()["message"]
