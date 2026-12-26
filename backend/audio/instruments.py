"""乐器注册表：元数据与启用状态。"""

from __future__ import annotations

from typing import Any

from backend.audio.synth.presets import PRESETS

FAMILY_ORDER = ["keys", "pluck", "bowed", "brass", "woodwind", "percussion", "synth", "drum"]

FAMILY_NAMES = {
    "keys": "键盘",
    "pluck": "拨弦",
    "bowed": "弓弦",
    "brass": "铜管",
    "woodwind": "木管",
    "percussion": "打击",
    "synth": "合成",
    "drum": "鼓组",
}


def list_instruments(
    states: dict[str, dict[str, Any]] | None = None,
    *,
    family: str = "",
    q: str = "",
    enabled_only: bool = False,
) -> list[dict[str, Any]]:
    states = states or {}
    result: list[dict[str, Any]] = []
    query = (q or "").strip().lower()
    for preset in PRESETS.values():
        state = states.get(preset["id"], {})
        enabled = bool(state.get("enabled", 1))
        if enabled_only and not enabled:
            continue
        if family and preset["family"] != family:
            continue
        if query and query not in preset["name"].lower() and query not in preset["id"].lower():
            continue
        result.append(
            {
                "id": preset["id"],
                "name": preset["name"],
                "family": preset["family"],
                "family_name": FAMILY_NAMES[preset["family"]],
                "engine": preset["engine"],
                "range": {"low": preset["low"], "high": preset["high"]},
                "default_gain_db": preset["params"]["gain_db"],
                "release": preset["params"]["release"],
                "pedal": preset.get("pedal", {"supported": False, "release": 3.0}),
                "enabled": enabled,
                "description": preset["description"],
                "gm_program": preset["gm_program"],
                "sort_order": int(state.get("sort_order", 0)),
            }
        )
    family_rank = {name: index for index, name in enumerate(FAMILY_ORDER)}
    result.sort(key=lambda item: (family_rank.get(item["family"], 99), item["sort_order"], item["name"]))
    return result


def get_instrument(instrument_id: str, states: dict[str, dict[str, Any]] | None = None) -> dict[str, Any] | None:
    preset = PRESETS.get(instrument_id)
    if preset is None:
        return None
    state = (states or {}).get(instrument_id, {})
    return {
        "id": preset["id"],
        "name": preset["name"],
        "family": preset["family"],
        "family_name": FAMILY_NAMES[preset["family"]],
        "engine": preset["engine"],
        "range": {"low": preset["low"], "high": preset["high"]},
        "default_gain_db": preset["params"]["gain_db"],
        "release": preset["params"]["release"],
        "pedal": preset.get("pedal", {"supported": False, "release": 3.0}),
        "enabled": bool(state.get("enabled", 1)),
        "description": preset["description"],
        "gm_program": preset["gm_program"],
        "params": preset["params"],
    }


def exists(instrument_id: str) -> bool:
    return instrument_id in PRESETS


def default_gain(instrument_id: str) -> float:
    preset = PRESETS.get(instrument_id)
    return float(preset["params"]["gain_db"]) if preset else -3.0


def family_counts(states: dict[str, dict[str, Any]] | None = None) -> list[dict[str, Any]]:
    counts: dict[str, int] = {name: 0 for name in FAMILY_ORDER}
    for instrument in list_instruments(states):
        counts[instrument["family"]] += 1
    return [
        {"key": key, "name": FAMILY_NAMES[key], "count": counts[key]}
        for key in FAMILY_ORDER
    ]
