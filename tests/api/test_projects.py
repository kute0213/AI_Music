"""项目接口：版本、乐观锁、导出。"""

import io


def create_project(client, headers, title="测试项目", **extra):
    response = client.post("/api/v1/projects", json={"title": title, **extra}, headers=headers)
    assert response.status_code == 201
    return response.get_json()["data"]["project"]


def test_create_and_get(client, user_headers):
    project = create_project(client, user_headers)
    detail = client.get(f"/api/v1/projects/{project['id']}", headers=user_headers)
    assert detail.status_code == 200
    assert detail.get_json()["data"]["project"]["score"]["schema"] == "score/v1"


def test_create_with_tempo_and_bars(client, user_headers):
    project = create_project(client, user_headers, "自定义项目", tempo=132, bars=24)
    assert project["tempo"] == 132
    assert project["bars"] == 24
    assert project["description"] == ""


def test_create_rejects_invalid_tempo(client, user_headers):
    response = client.post("/api/v1/projects", json={"title": "越界", "tempo": 999}, headers=user_headers)
    assert response.status_code == 400
    assert response.get_json()["code"] == 40003


def test_save_and_version(client, user_headers):
    project = create_project(client, user_headers, "版本测试")
    detail = client.get(f"/api/v1/projects/{project['id']}", headers=user_headers).get_json()["data"]["project"]
    score = detail["score"]
    score["tracks"][0]["notes"] = [{"pitch": "C4", "start": 0, "duration": 1, "velocity": 100}]
    saved = client.put(
        f"/api/v1/projects/{project['id']}",
        json={"version": detail["version"], "score": score},
        headers=user_headers,
    )
    assert saved.status_code == 200
    assert saved.get_json()["data"]["version"] == detail["version"] + 1

    versions = client.get(f"/api/v1/projects/{project['id']}/versions", headers=user_headers)
    assert versions.get_json()["data"]["total"] >= 1


def test_optimistic_lock(client, user_headers):
    project = create_project(client, user_headers, "锁测试")
    detail = client.get(f"/api/v1/projects/{project['id']}", headers=user_headers).get_json()["data"]["project"]
    payload = {"version": detail["version"], "score": detail["score"]}
    first = client.put(f"/api/v1/projects/{project['id']}", json=payload, headers=user_headers)
    assert first.status_code == 200
    second = client.put(f"/api/v1/projects/{project['id']}", json=payload, headers=user_headers)
    assert second.status_code == 409
    assert second.get_json()["code"] == 40902


def test_template_cannot_delete(client, admin_headers):
    templates = client.get("/api/v1/projects/templates").get_json()["data"]["items"]
    assert templates
    response = client.delete(f"/api/v1/projects/{templates[0]['id']}", headers=admin_headers)
    assert response.status_code == 403


def test_import_invalid_json(client, user_headers):
    response = client.post(
        "/api/v1/projects/import",
        data={"file": (io.BytesIO(b"not json"), "bad.json")},
        headers=user_headers,
        content_type="multipart/form-data",
    )
    assert response.status_code == 400
    assert response.get_json()["code"] == 40004


def test_track_release_and_pedal_roundtrip(client, user_headers):
    """轨道释音与延音踏板随乐谱保存/读取。"""
    project = create_project(client, user_headers, "踏板测试")
    detail = client.get(f"/api/v1/projects/{project['id']}", headers=user_headers).get_json()["data"]["project"]
    track = detail["score"]["tracks"][0]
    assert track["release"] > 0
    assert track["pedal"] is False
    assert track["pedal_release"] >= 0.2

    track["release"] = 1.2
    track["pedal"] = True
    track["pedal_release"] = 3.5
    saved = client.put(
        f"/api/v1/projects/{project['id']}",
        json={"version": detail["version"], "score": detail["score"]},
        headers=user_headers,
    )
    assert saved.status_code == 200
    again = client.get(f"/api/v1/projects/{project['id']}", headers=user_headers).get_json()["data"]["project"]
    stored = again["score"]["tracks"][0]
    assert stored["release"] == 1.2
    assert stored["pedal"] is True
    assert stored["pedal_release"] == 3.5


def test_midi_export(client, user_headers):
    project = create_project(client, user_headers, "MIDI 导出")
    response = client.get(f"/api/v1/projects/{project['id']}/export?format=midi", headers=user_headers)
    assert response.status_code == 200
    assert response.data[:4] == b"MThd"


def test_import_midi(client, user_headers):
    """项目库可直接导入 .mid，速度与音符按文件还原。"""
    from backend.audio.midi_writer import build_midi
    from backend.audio.score import Score, empty_score

    payload = empty_score("MIDI 源", bars=4)
    payload["settings"]["tempo"] = 150
    payload["tracks"][0]["notes"] = [
        {"pitch": "C4", "start": 0, "duration": 1, "velocity": 96},
        {"pitch": "E4", "start": 1, "duration": 1, "velocity": 88},
    ]
    raw = build_midi(Score.from_dict(payload))
    response = client.post(
        "/api/v1/projects/import",
        data={"file": (io.BytesIO(raw), "原曲.mid")},
        headers=user_headers,
        content_type="multipart/form-data",
    )
    assert response.status_code == 201
    project = response.get_json()["data"]["project"]
    assert project["title"] == "原曲"
    assert project["tempo"] == 150
    detail = client.get(f"/api/v1/projects/{project['id']}", headers=user_headers).get_json()["data"]["project"]
    notes = detail["score"]["tracks"][0]["notes"]
    assert [note["pitch"] for note in notes] == ["C4", "E4"]
