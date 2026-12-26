"""鼓组键位映射（GM 兼容）。"""

from __future__ import annotations

# 显示顺序（钢琴卷帘纵轴由高到低排列）
DRUM_ORDER = [
    "crash",
    "ride",
    "hihat_open",
    "hihat_closed",
    "tambourine",
    "shaker",
    "cowbell",
    "clap",
    "rim",
    "snare",
    "tom_high",
    "tom_mid",
    "tom_low",
    "kick",
]

DRUM_MAP: dict[str, int] = {
    "kick": 36,
    "rim": 37,
    "snare": 38,
    "clap": 39,
    "tom_low": 41,
    "hihat_closed": 42,
    "tom_mid": 45,
    "hihat_open": 46,
    "tom_high": 48,
    "crash": 49,
    "ride": 51,
    "tambourine": 54,
    "cowbell": 56,
    "shaker": 70,
}

DRUM_LABELS: dict[str, str] = {
    "kick": "底鼓",
    "rim": "鼓边",
    "snare": "军鼓",
    "clap": "拍手",
    "tom_low": "低嗵",
    "tom_mid": "中嗵",
    "tom_high": "高嗵",
    "hihat_closed": "闭镲",
    "hihat_open": "开镲",
    "crash": "吊镲",
    "ride": "叮叮镲",
    "shaker": "沙锤",
    "tambourine": "铃鼓",
    "cowbell": "牛铃",
}

DRUM_KIT_ID = "drum_kit_standard"


def is_drum_key(key: str) -> bool:
    return key in DRUM_MAP


def drum_key_to_midi(key: str) -> int:
    return DRUM_MAP.get(key, 38)


def drum_sort_index(key: str) -> int:
    return DRUM_ORDER.index(key) if key in DRUM_ORDER else len(DRUM_ORDER)


def drum_kit_payload() -> list[dict]:
    return [
        {"key": key, "label": DRUM_LABELS[key], "midi": DRUM_MAP[key]}
        for key in DRUM_ORDER
    ]
