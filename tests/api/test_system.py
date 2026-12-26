"""系统接口：健康检查与运行配置。"""


def test_health(client):
    response = client.get("/api/v1/system/health")
    assert response.status_code == 200
    data = response.get_json()["data"]
    assert data["status"] in {"ok", "degraded"}
    assert data["db"] == "ok"
    assert data["version"]
    assert data["name"]
    assert "ffmpeg" in data


def test_public_config(client):
    response = client.get("/api/v1/system/config")
    assert response.status_code == 200
    data = response.get_json()["data"]
    assert data["app_name"]
    assert data["max_upload_mb"] >= 1
    assert data["max_render_seconds"] >= 30
    assert "site_name" not in data
    assert "allow_register" not in data
