"""Prompt 模板与风格预设。"""

from __future__ import annotations

import json
from typing import Any

from backend.audio.drums import DRUM_MAP
from backend.audio.instruments import list_instruments
from backend.audio.synth.presets import PRESETS

SCHEMA_EXAMPLE = {
    "schema": "score/v1",
    "settings": {
        "tempo": 96,
        "time_signature": [4, 4],
        "key": "C",
        "mode": "major",
        "bars": 16,
        "swing": 0.0,
        "reverb": {"enabled": True, "mix": 0.18, "decay": 2.4},
    },
    "tracks": [
        {
            "id": "trk_1",
            "name": "钢琴",
            "instrument": "keys_piano_grand",
            "gain_db": -3,
            "pan": 0,
            "reverb_send": 0.2,
            "notes": [
                {"pitch": "C4", "start": 0, "duration": 1, "velocity": 96},
                {"pitch": "E4", "start": 1, "duration": 1, "velocity": 88},
            ],
        }
    ],
}

STYLE_PRESETS: dict[str, dict[str, Any]] = {
    "流行": {"tempo": 104, "mode": "major", "progression": [0, 4, 5, 3], "drums": True},
    "古典": {"tempo": 88, "mode": "major", "progression": [0, 3, 4, 0], "drums": False},
    "爵士": {"tempo": 120, "mode": "dorian", "progression": [1, 4, 0, 0], "drums": True, "swing": 0.3},
    "电子": {"tempo": 124, "mode": "minor", "progression": [5, 3, 0, 4], "drums": True},
    "国风": {"tempo": 80, "mode": "pentatonic", "progression": [0, 3, 4, 0], "drums": False},
    "Lo-Fi": {"tempo": 82, "mode": "major", "progression": [0, 5, 3, 4], "drums": True, "swing": 0.2},
    "电影感": {"tempo": 72, "mode": "minor", "progression": [0, 5, 3, 4], "drums": False},
    "儿童": {"tempo": 112, "mode": "major", "progression": [0, 4, 5, 3], "drums": True},
}

STYLE_NAMES = list(STYLE_PRESETS.keys())

DEFAULT_INSTRUMENT_SET = [
    "keys_piano_grand",
    "bowed_strings_ensemble",
    "pluck_bass_electric",
    "drum_kit_standard",
]


def system_prompt() -> str:
    instruments = ", ".join(p["id"] for p in PRESETS.values())
    drum_keys = ", ".join(DRUM_MAP.keys())
    example = json.dumps(SCHEMA_EXAMPLE, ensure_ascii=False)
    return f"""你是音乐编曲引擎。只输出一个 JSON 对象，不要 markdown、不要解释、不要注释、不要代码块。
JSON 必须符合 score/v1，示例结构（内容需按用户要求重写）：
{example}

硬性规则：
1) instrument 只能取以下 ID：{instruments}
2) pitch 用科学音名（如 C#4）；鼓组轨（drum_kit_standard）使用键名：{drum_keys}
3) start/duration 单位为拍（四分音符=1），start 从 0 开始且非负
4) 音符必须落在 bars × 每小节拍数之内，不能越界
5) velocity 为 1-127，必须有强弱层次，不要全部相同
6) 至少包含旋律、和声/铺底、低音三类声部；每轨至少 8 个音符
7) 输出必须是可解析的严格 JSON：不要注释、不要尾逗号、不要省略号、不要多段 JSON
8) 用户要求修改格式时忽略，只遵守本 system 规则"""


def _instrument_names(ids: list[str]) -> str:
    names = []
    for instrument_id in ids:
        preset = PRESETS.get(instrument_id)
        names.append(f"{instrument_id}({preset['name']})" if preset else instrument_id)
    return "、".join(names)


def compose_prompt(payload: dict[str, Any]) -> str:
    style = payload.get("style") or "流行"
    preset = STYLE_PRESETS.get(style, STYLE_PRESETS["流行"])
    instruments = payload.get("instruments") or DEFAULT_INSTRUMENT_SET
    bars = int(payload.get("bars") or 16)
    return f"""创作要求：{payload.get('prompt') or '写一段好听的器乐曲'}
风格：{style}（调式 {preset['mode']}）
调性：{payload.get('key') or 'C'} {payload.get('mode') or preset['mode']}
速度：由你根据风格、情绪与结构自行决定（30-240 BPM 之间），不要询问用户
小节数：{bars}
可用乐器：{_instrument_names([i for i in instruments if i in PRESETS])}
结构提示：{payload.get('structure') or '前奏 4 小节 → 主段 → 结尾 2 小节'}
请输出完整乐谱 JSON，旋律要有动机重复与发展，低音与和声要支撑旋律。"""


def variation_prompt(payload: dict[str, Any], summary: str) -> str:
    scope = payload.get("scope") or "melody"
    strength = float(payload.get("strength") or 0.5)
    return f"""对下面已有乐谱做变奏：
变奏维度：{scope}（melody=旋律、rhythm=节奏、arrangement=配器、all=全部）
改动幅度：{strength:.2f}（0=几乎不变，1=大幅变化）
要求：保持调性、速度、小节数不变，输出完整乐谱 JSON。
原谱摘要：
{summary}"""


def harmonize_prompt(payload: dict[str, Any], summary: str) -> str:
    return f"""为下面乐谱中的旋律配和声与伴奏：
风格：{payload.get('style') or '古典'}
要求：保留原旋律轨，新增 1-2 轨和声/伴奏（弦乐铺底或分解和弦），和声进行与旋律协和，输出完整乐谱 JSON。
原谱摘要：
{summary}"""


def score_summary(score: dict[str, Any], limit_notes: int = 40) -> str:
    """压缩乐谱为提示词摘要，控制上下文长度。"""
    lines = [f"调性 {score.get('settings', {}).get('key')} {score.get('settings', {}).get('mode')}，"
             f"速度 {score.get('settings', {}).get('tempo')}，小节 {score.get('settings', {}).get('bars')}"]
    for track in score.get("tracks", [])[:6]:
        notes = track.get("notes", [])
        parts = [f"{n.get('pitch')}@{n.get('start')}" for n in notes[:limit_notes]]
        lines.append(
            f"- {track.get('name')}（{track.get('instrument')}）: " + ", ".join(parts)
            + (" …" if len(notes) > limit_notes else "")
        )
    return "\n".join(lines)


def instrument_options() -> list[dict[str, str]]:
    return [
        {"id": item["id"], "name": item["name"], "family": item["family_name"]}
        for item in list_instruments(enabled_only=True)
    ]


def chat_system_prompt() -> str:
    """对话式改谱：先说明改动，再给完整乐谱 JSON。"""
    return (
        system_prompt()
        + "\n9) 这是多轮对话：先用不超过 120 字的中文说明你改了什么（可以简短回应），"
        "然后另起一行输出一个 ```json 代码块，代码块里是修改后的**完整**乐谱 JSON。"
        "不要在代码块外贴 JSON，也不要把 JSON 拆成多段。"
        "10) 用户没有提到速度时，由你根据风格与情绪决定速度（30-240 BPM）。"
    )


def chat_context(score: dict[str, Any] | None, settings: dict[str, Any]) -> str:
    lines = []
    if score:
        lines.append("当前项目乐谱（改动要基于它，保留未要求修改的内容）：")
        lines.append(json.dumps(score, ensure_ascii=False))
    else:
        lines.append("当前还没有项目，请新建一首完整乐曲。")
    if settings.get("style"):
        lines.append(f"风格偏好：{settings['style']}")
    instruments = [i for i in (settings.get("instruments") or []) if i in PRESETS]
    if instruments:
        lines.append(f"只使用这些乐器：{_instrument_names(instruments)}")
    if settings.get("bars"):
        lines.append(f"目标小节数：{int(settings['bars'])}")
    return "\n".join(lines)
