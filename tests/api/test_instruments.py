"""乐器接口。"""


def test_list_instruments(client):
    response = client.get("/api/v1/instruments")
    data = response.get_json()["data"]
    assert response.status_code == 200
    assert len(data["items"]) >= 42
    assert data["families"]


def test_preview_wav(client):
    response = client.get("/api/v1/instruments/keys_piano_grand/preview.wav?note=C4&duration=1")
    assert response.status_code == 200
    assert response.mimetype == "audio/wav"
    assert response.data[:4] == b"RIFF"


def test_preview_out_of_range(client):
    response = client.get("/api/v1/instruments/wood_flute/preview.wav?note=C1")
    assert response.status_code == 400


def test_drum_kit(client):
    response = client.get("/api/v1/instruments/drum-kit")
    items = response.get_json()["data"]["items"]
    assert len(items) == 14
    assert all("key" in item and "midi" in item for item in items)


def test_unknown_instrument(client):
    assert client.get("/api/v1/instruments/nope").status_code == 404
