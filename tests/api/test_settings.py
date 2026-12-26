"""本地设置接口：偏好、乐器、渲染任务、维护。"""


def test_info(client, admin_headers):
    response = client.get("/api/v1/settings/info", headers=admin_headers)
    assert response.status_code == 200
    data = response.get_json()["data"]
    assert data["version"]
    assert "renders_bytes" in data["storage"]
    assert "provider" in data["ai"]


def test_settings(client, admin_headers):
    current = client.get("/api/v1/settings", headers=admin_headers)
    assert current.status_code == 200
    payload = current.get_json()["data"]["settings"]
    assert payload["max_render_seconds"]
    assert "ai_api_key" in payload and "ai_api_key_set" in payload
    assert "site_name" not in payload

    updated = client.put(
        "/api/v1/settings",
        json={"max_render_seconds": "600", "unknown_key": "ignored"},
        headers=admin_headers,
    )
    assert updated.status_code == 200
    assert updated.get_json()["data"]["updated"] == ["max_render_seconds"]
    assert updated.get_json()["data"]["settings"]["max_render_seconds"] == "600"

    client.put("/api/v1/settings", json={"max_render_seconds": "480"}, headers=admin_headers)


def test_instrument_toggle(client, admin_headers):
    listing = client.get("/api/v1/settings/instruments", headers=admin_headers)
    items = listing.get_json()["data"]["items"]
    assert len(items) >= 42
    target = items[0]["id"]

    off = client.patch(f"/api/v1/settings/instruments/{target}", json={"enabled": False}, headers=admin_headers)
    assert off.status_code == 200
    assert off.get_json()["data"]["enabled"] is False
    disabled = client.get(f"/api/v1/instruments/{target}")
    assert disabled.get_json()["data"]["instrument"]["enabled"] is False

    on = client.patch(f"/api/v1/settings/instruments/{target}", json={"enabled": True}, headers=admin_headers)
    assert on.get_json()["data"]["enabled"] is True
    assert client.patch(f"/api/v1/settings/instruments/{target}", json={}, headers=admin_headers).status_code == 400
    assert client.patch("/api/v1/settings/instruments/nope", json={"enabled": True}, headers=admin_headers).status_code == 404


def test_render_jobs_and_cleanup(client, admin_headers):
    project = client.post(
        "/api/v1/projects", json={"title": "任务测试"}, headers=admin_headers
    ).get_json()["data"]["project"]
    job = client.post(
        "/api/v1/renders",
        json={"project_id": project["id"], "format": "wav"},
        headers=admin_headers,
    ).get_json()["data"]

    listing = client.get("/api/v1/settings/renders?status=pending", headers=admin_headers)
    assert listing.status_code == 200
    ids = [item["id"] for item in listing.get_json()["data"]["items"]]
    assert job["job_id"] in ids

    retried = client.post(f"/api/v1/settings/renders/{job['job_id']}/retry", headers=admin_headers)
    assert retried.status_code == 200

    cleanup = client.post(
        "/api/v1/settings/maintenance/cleanup", json={"scope": "tmp"}, headers=admin_headers
    )
    assert cleanup.status_code == 200
    assert cleanup.get_json()["data"]["scope"] == "tmp"
    assert (
        client.post(
            "/api/v1/settings/maintenance/cleanup", json={"scope": "everything"}, headers=admin_headers
        ).status_code
        == 400
    )

    assert client.delete(f"/api/v1/settings/renders/{job['job_id']}", headers=admin_headers).status_code == 200
    assert client.delete(f"/api/v1/settings/renders/{job['job_id']}", headers=admin_headers).status_code == 404


def test_test_ai_without_provider(client, admin_headers):
    response = client.post("/api/v1/settings/test-ai", headers=admin_headers)
    assert response.status_code == 400
    assert response.get_json()["code"] == 40003


def test_test_ai_uses_form_overrides(client, admin_headers, monkeypatch):
    """测试连通性时使用表单当前值，且不写入设置。"""
    from backend.ai import provider

    captured = {}

    def fake_test(config):
        captured.update(
            provider=config.provider,
            base_url=config.base_url,
            model=config.model,
            api_key=config.api_key,
        )
        return {"ok": True, "latency_hint": "{}", "usage": {}}

    monkeypatch.setattr(provider, "test_connection", fake_test)
    response = client.post(
        "/api/v1/settings/test-ai",
        json={"ai_provider": "deepseek", "ai_model": "deepseek-reasoner", "ai_api_key": "sk-test"},
        headers=admin_headers,
    )
    assert response.status_code == 200
    assert captured["provider"] == "deepseek"
    assert captured["base_url"] == "https://api.deepseek.com/v1"
    assert captured["model"] == "deepseek-reasoner"
    assert captured["api_key"] == "sk-test"

    settings = client.get("/api/v1/settings", headers=admin_headers).get_json()["data"]["settings"]
    assert settings["ai_model"] != "deepseek-reasoner"
