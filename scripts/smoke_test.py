"""端到端冒烟测试（仅用标准库，无需浏览器）。

用法：
    python scripts/smoke_test.py --base http://127.0.0.1:8000
    python scripts/smoke_test.py --render-bench
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.error
import urllib.request
from typing import Any

MELODIC = [
    "keys_piano_grand",
    "pluck_guitar_steel",
    "bowed_strings_ensemble",
    "brass_section",
    "wood_flute",
    "pluck_bass_electric",
    "keys_organ_drawbar",
]
DRUM = "drum_kit_standard"


class SmokeError(RuntimeError):
    pass


class Api:
    def __init__(self, base: str) -> None:
        self.base = base.rstrip("/")

    def call(
        self,
        method: str,
        path: str,
        payload: dict[str, Any] | None = None,
        token: str = "",
        raw: bool = False,
        timeout: float = 30.0,
    ):
        data = None
        headers = {"Accept": "application/json"}
        if payload is not None:
            data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            headers["Content-Type"] = "application/json"
        if token:
            headers["Authorization"] = f"Bearer {token}"
        request = urllib.request.Request(self.base + path, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                body = response.read()
                return response.status, body if raw else _json(body)
        except urllib.error.HTTPError as exc:
            body = exc.read()
            if raw:
                return exc.code, body
            return exc.code, _json(body)
        except urllib.error.URLError as exc:
            raise SmokeError(f"无法连接 {self.base}：{exc.reason}") from exc

    def data(self, method: str, path: str, payload: dict[str, Any] | None = None, token: str = "") -> Any:
        status, body = self.call(method, path, payload, token)
        if status >= 400 or not isinstance(body, dict) or body.get("code") != 0:
            message = body.get("message") if isinstance(body, dict) else body
            raise SmokeError(f"{method} {path} -> HTTP {status}：{message}")
        return body.get("data")


def _json(raw: bytes) -> Any:
    try:
        return json.loads(raw.decode("utf-8") or "{}")
    except (UnicodeDecodeError, json.JSONDecodeError):
        return {"code": -1, "message": raw[:200].decode("utf-8", "ignore")}


def step(name: str, detail: str = "") -> None:
    suffix = f"（{detail}）" if detail else ""
    print(f"PASS  {name}{suffix}")


def build_score(base: dict[str, Any], bars: int) -> dict[str, Any]:
    score = json.loads(json.dumps(base))
    score["settings"]["bars"] = bars
    score["settings"]["tempo"] = 120
    tracks = []
    for index, instrument in enumerate(MELODIC):
        notes = []
        for bar in range(bars):
            for beat in range(4):
                start = bar * 4 + beat
                notes.append(
                    {
                        "pitch": ["C4", "E4", "G4", "B4", "D4", "F4", "A4"][index % 7],
                        "start": start,
                        "duration": 0.45,
                        "velocity": 88,
                    }
                )
        tracks.append(
            {
                "id": f"trk_{index + 1}",
                "name": instrument,
                "instrument": instrument,
                "gain_db": -8.0,
                "pan": 0.0,
                "mute": False,
                "solo": False,
                "reverb_send": 0.2,
                "octave_shift": 0,
                "notes": notes,
            }
        )
    drum_notes = []
    for bar in range(bars):
        for beat in range(4):
            drum_notes.append({"pitch": "kick", "start": bar * 4 + beat, "duration": 0.2, "velocity": 104})
            drum_notes.append(
                {"pitch": "hihat_closed", "start": bar * 4 + beat + 0.5, "duration": 0.2, "velocity": 76}
            )
        drum_notes.append({"pitch": "snare", "start": bar * 4 + 1, "duration": 0.2, "velocity": 98})
        drum_notes.append({"pitch": "snare", "start": bar * 4 + 3, "duration": 0.2, "velocity": 98})
    tracks.append(
        {
            "id": "trk_drum",
            "name": "鼓组",
            "instrument": DRUM,
            "gain_db": -8.0,
            "pan": 0.0,
            "mute": False,
            "solo": False,
            "reverb_send": 0.1,
            "octave_shift": 0,
            "notes": drum_notes,
        }
    )
    score["tracks"] = tracks
    return score


def poll_render(api: Api, job_id: str, timeout: float = 180.0) -> dict[str, Any]:
    deadline = time.time() + timeout
    while time.time() < deadline:
        job = api.data("GET", f"/api/v1/renders/{job_id}")
        if job["status"] == "done":
            return job
        if job["status"] == "failed":
            raise SmokeError(f"渲染失败：{job.get('error')}")
        time.sleep(0.5)
    raise SmokeError(f"渲染超时（>{timeout:.0f}s）")


def run(base: str, bench: bool) -> int:
    api = Api(base)
    health = api.data("GET", "/api/v1/system/health")
    step("健康检查", str(health.get("status", "ok")))
    api.data("GET", "/api/v1/system/config")
    step("公开配置")

    instruments = api.data("GET", "/api/v1/instruments")
    count = len(instruments["items"])
    if count < 42:
        raise SmokeError(f"乐器数量异常：{count}")
    step("乐器库", f"{count} 件")

    project = api.data("POST", "/api/v1/projects", {"title": "冒烟曲目"})["project"]
    detail = api.data("GET", f"/api/v1/projects/{project['id']}")["project"]
    score = detail["score"]
    score["settings"]["bars"] = 4
    score["tracks"][0]["notes"] = [
        {"pitch": "C4", "start": 0, "duration": 1, "velocity": 100},
        {"pitch": "E4", "start": 1, "duration": 1, "velocity": 92},
        {"pitch": "G4", "start": 2, "duration": 2, "velocity": 96},
    ]
    saved = api.data(
        "PUT",
        f"/api/v1/projects/{project['id']}",
        {"version": detail["version"], "score": score},
    )
    step("保存工程", f"version={saved['version']}")

    generated = api.data(
        "POST",
        "/api/v1/ai/compose",
        {"prompt": "轻快的夏日清晨", "style": "流行", "bars": 8, "instruments": MELODIC[:3]},
    )
    tracks = len(generated["score"]["tracks"])
    if tracks < 2:
        raise SmokeError(f"AI 生成轨道数异常：{tracks}")
    mode = "本地降级" if generated["meta"].get("degraded") else generated["meta"].get("provider")
    step("AI 生成", f"{tracks} 轨 / {mode}")

    job = api.data("POST", "/api/v1/renders", {"project_id": project["id"], "format": "mp3"})
    finished = poll_render(api, job["job_id"])
    status, audio = api.call(
        "GET", f"/api/v1/renders/{job['job_id']}/download", raw=True, timeout=60
    )
    if status != 200 or len(audio) < 1024:
        raise SmokeError(f"下载渲染产物失败：HTTP {status}，{len(audio)} bytes")
    step("渲染导出", f"{finished.get('duration_sec')}s / {len(audio) // 1024}KB")

    if bench:
        bench_project = api.data("POST", "/api/v1/projects", {"title": "渲染基准"})["project"]
        bench_detail = api.data("GET", f"/api/v1/projects/{bench_project['id']}")["project"]
        dense = build_score(bench_detail["score"], bars=64)
        api.data(
            "PUT",
            f"/api/v1/projects/{bench_project['id']}",
            {"version": bench_detail["version"], "score": dense},
        )
        started = time.time()
        bench_job = api.data(
            "POST", "/api/v1/renders", {"project_id": bench_project["id"], "format": "wav"}
        )
        result = poll_render(api, bench_job["job_id"], timeout=300)
        elapsed = time.time() - started
        step("渲染基准", f"8 轨 / {result.get('duration_sec')}s 音频，耗时 {elapsed:.2f}s")

    api.call("DELETE", f"/api/v1/projects/{project['id']}")
    print("冒烟完成：全部通过")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="MonoStudio 端到端冒烟")
    parser.add_argument("--base", default="http://127.0.0.1:8000", help="服务地址")
    parser.add_argument("--render-bench", action="store_true", help="附加 8 轨渲染基准")
    args = parser.parse_args()
    try:
        return run(args.base, args.render_bench)
    except SmokeError as exc:
        print(f"FAIL  {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
