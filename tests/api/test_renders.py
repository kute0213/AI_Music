"""渲染接口与渲染引擎。"""

import numpy as np

from backend.audio.renderer import render_score
from backend.audio.score import empty_score


def make_project(client, headers, title="渲染曲目"):
    project = client.post("/api/v1/projects", json={"title": title}, headers=headers).get_json()["data"]["project"]
    detail = client.get(f"/api/v1/projects/{project['id']}", headers=headers).get_json()["data"]["project"]
    score = detail["score"]
    score["settings"]["bars"] = 4
    score["tracks"][0]["notes"] = [
        {"pitch": "C4", "start": 0, "duration": 1, "velocity": 100},
        {"pitch": "E4", "start": 1, "duration": 1, "velocity": 90},
    ]
    client.put(
        f"/api/v1/projects/{project['id']}",
        json={"version": detail["version"], "score": score},
        headers=headers,
    )
    return project


def test_create_render(client, user_headers):
    project = make_project(client, user_headers)
    response = client.post(
        "/api/v1/renders",
        json={"project_id": project["id"], "format": "mp3", "sample_rate": 44100},
        headers=user_headers,
    )
    assert response.status_code == 202
    job = response.get_json()["data"]
    assert job["status"] == "pending"
    status = client.get(f"/api/v1/renders/{job['job_id']}", headers=user_headers)
    assert status.status_code == 200
    assert status.get_json()["data"]["kind"] == "export"


def test_invalid_format(client, user_headers):
    project = make_project(client, user_headers)
    response = client.post(
        "/api/v1/renders",
        json={"project_id": project["id"], "format": "flac"},
        headers=user_headers,
    )
    assert response.status_code == 400


def test_preview_limit(client, user_headers):
    score = empty_score("预览", bars=64, tempo=120)
    score["tracks"][0]["notes"] = [
        {"pitch": "C4", "start": index * 4, "duration": 1, "velocity": 90} for index in range(64)
    ]
    response = client.post(
        "/api/v1/renders/preview", json={"score": score, "max_seconds": 10}, headers=user_headers
    )
    assert response.status_code == 202
    job = response.get_json()["data"]
    assert job["kind"] == "preview"
    client.delete(f"/api/v1/renders/{job['job_id']}", headers=user_headers)


def test_render_engine_output():
    score = empty_score("引擎", bars=2, tempo=120)
    score["tracks"][0]["notes"] = [
        {"pitch": "C4", "start": 0, "duration": 1, "velocity": 100},
        {"pitch": "G4", "start": 1, "duration": 1, "velocity": 90},
    ]
    audio, parsed = render_score(score)
    assert audio.ndim == 2 and audio.shape[1] == 2
    assert audio.dtype == np.float32
    assert np.isfinite(audio).all()
    assert 0.1 < float(np.abs(audio).max()) <= 1.0
    assert parsed.note_count() == 2


def test_render_engine_mute():
    score = empty_score("静音", bars=2)
    score["tracks"][0]["notes"] = [{"pitch": "C4", "start": 0, "duration": 1, "velocity": 100}]
    score["tracks"][0]["mute"] = True
    audio, _parsed = render_score(score)
    assert float(np.abs(audio).max()) < 1e-4
