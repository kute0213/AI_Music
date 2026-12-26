"""录音接口：上传、列表、流式播放、重命名、删除、越权。"""

import io
import wave


def make_wav(seconds: float = 0.3, rate: int = 22050) -> bytes:
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(rate)
        frames = b"\x00\x00" * int(rate * seconds)
        handle.writeframes(frames)
    return buffer.getvalue()


def upload(client, headers, name="take.wav", title="我的录音", content=None):
    payload = content if content is not None else make_wav()
    return client.post(
        "/api/v1/recordings",
        data={"file": (io.BytesIO(payload), name), "title": title, "duration_sec": "0.3"},
        headers=headers,
        content_type="multipart/form-data",
    )


def test_upload_and_list(client, user_headers):
    response = upload(client, user_headers)
    assert response.status_code == 201
    recording = response.get_json()["data"]
    assert recording["title"] == "我的录音"
    assert recording["size_bytes"] > 0
    assert recording["stream_url"].endswith("/stream")

    listing = client.get("/api/v1/recordings?page=1&size=10", headers=user_headers)
    assert listing.status_code == 200
    ids = [item["id"] for item in listing.get_json()["data"]["items"]]
    assert recording["id"] in ids


def test_stream_and_rename(client, user_headers):
    recording = upload(client, user_headers).get_json()["data"]
    stream = client.get(f"/api/v1/recordings/{recording['id']}/stream", headers=user_headers)
    assert stream.status_code == 200
    assert stream.data[:4] == b"RIFF"

    renamed = client.patch(
        f"/api/v1/recordings/{recording['id']}",
        json={"title": "第二版"},
        headers=user_headers,
    )
    assert renamed.status_code == 200
    assert renamed.get_json()["data"]["recording"]["title"] == "第二版"

    empty = client.patch(
        f"/api/v1/recordings/{recording['id']}",
        json={"title": "  "},
        headers=user_headers,
    )
    assert empty.status_code == 400


def test_reject_bad_file(client, user_headers):
    bad_ext = upload(client, user_headers, name="note.txt")
    assert bad_ext.status_code == 400
    assert bad_ext.get_json()["code"] == 40005

    fake = upload(client, user_headers, name="fake.wav", content=b"not-audio" * 20)
    assert fake.status_code == 400
    assert fake.get_json()["code"] == 40005

    missing = client.post(
        "/api/v1/recordings",
        data={"title": "空"},
        headers=user_headers,
        content_type="multipart/form-data",
    )
    assert missing.status_code == 400


def test_delete(client, user_headers):
    recording = upload(client, user_headers).get_json()["data"]
    deleted = client.delete(f"/api/v1/recordings/{recording['id']}", headers=user_headers)
    assert deleted.status_code == 200
    assert client.get(f"/api/v1/recordings/{recording['id']}", headers=user_headers).status_code == 404


def test_bad_pagination(client, user_headers):
    assert client.get("/api/v1/recordings?page=abc", headers=user_headers).status_code == 400
    clamped = client.get("/api/v1/recordings?page=0&size=999", headers=user_headers)
    assert clamped.status_code == 200
    assert clamped.get_json()["data"]["size"] == 100
