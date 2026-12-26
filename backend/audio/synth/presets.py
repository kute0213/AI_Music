"""42 件乐器参数预设（唯一数据源）。

新增乐器：在本文件添加 _def(...)，同时在 docs/06 表格登记。
所有参数含义见 docs/06 §4。
"""

from __future__ import annotations

from typing import Any

BASE_PARAMS: dict[str, Any] = {
    # 包络
    "attack": 0.005,
    "decay": 1.4,
    "sustain": 0.25,
    "release": 0.25,
    # 加法
    "partials": 10,
    "inharmonicity": 0.0,
    "slope": 1.2,
    "partial_decay": 2.5,
    # 噪声与音色
    "noise": 0.0,
    "noise_band": (1200.0, 3800.0),
    "brightness": 1.0,
    "detune_cents": 0.0,
    "voices": 1,
    # 颤音
    "vibrato_rate": 0.0,
    "vibrato_depth": 0.0,
    "vibrato_delay": 0.12,
    # FM
    "fm_ratio": 1.0,
    "fm_index": 0.0,
    "fm_tau": 0.35,
    "fm_tine": 0.0,
    # Karplus-Strong
    "ks_damp": 0.997,
    "ks_bright": 0.5,
    "pick_noise": 0.0,
    # 减法滤波
    "filter_cutoff": 0.0,
    "filter_q": 0.8,
    "filter_env": 0.0,
    "filter_tau": 0.25,
    # 共振峰
    "formants": (),
    "formant_gains": (),
    # 起音音高
    "pitch_drop": 0.0,
    "pitch_drop_tau": 0.04,
    # 混音
    "gain_db": -3.0,
    "pan": 0.0,
    "reverb_send": 0.18,
}


def _def(
    instrument_id: str,
    name: str,
    family: str,
    engine: str,
    low: str,
    high: str,
    gm_program: int,
    description: str,
    pedal_release: float = 0.0,
    **params: Any,
) -> dict[str, Any]:
    """定义一件乐器。

    pedal_release > 0 表示该乐器有延音踏板（制音器），值为踩住踏板时的释音时间（秒）。
    """
    merged = dict(BASE_PARAMS)
    merged.update(params)
    return {
        "id": instrument_id,
        "name": name,
        "family": family,
        "engine": engine,
        "low": low,
        "high": high,
        "gm_program": gm_program,
        "description": description,
        "pedal": {
            "supported": pedal_release > 0,
            "release": round(pedal_release if pedal_release > 0 else 3.0, 2),
        },
        "params": merged,
    }


PRESETS: dict[str, dict[str, Any]] = {}


def _register(preset: dict[str, Any]) -> None:
    PRESETS[preset["id"]] = preset


# ---------------- 键盘 keys ----------------

_register(_def(
    "keys_piano_grand", "三角钢琴", "keys", "additive", "A0", "C8", 0,
    "三角钢琴：加法合成 + 不谐和泛音 + 击槌噪声 + 击弦位置梳状染色",
    pedal_release=4.0,
    attack=0.004, decay=2.6, sustain=0.0, release=0.35,
    partials=14, inharmonicity=0.0004, slope=1.15, partial_decay=2.2,
    strike_position=0.12, thump=0.1,
    noise=0.045, noise_band=(1500.0, 4200.0), brightness=1.0,
    gain_db=-3.0, reverb_send=0.22,
))
_register(_def(
    "keys_piano_upright", "立式钢琴", "keys", "additive", "A0", "C7", 1,
    "泛音更少、箱体共鸣更强的立式钢琴",
    pedal_release=3.0,
    attack=0.005, decay=2.1, sustain=0.0, release=0.3,
    partials=9, inharmonicity=0.0007, slope=1.35, partial_decay=1.9,
    strike_position=0.16, thump=0.14,
    noise=0.06, noise_band=(900.0, 3000.0), brightness=0.8,
    gain_db=-3.5, reverb_send=0.2,
))
_register(_def(
    "keys_epiano_rhodes", "电钢琴", "keys", "fm", "A1", "C7", 4,
    "2 算子 FM + 金属 tine 音",
    pedal_release=3.5,
    attack=0.003, decay=1.9, sustain=0.05, release=0.3,
    fm_ratio=1.0, fm_index=3.2, fm_tau=0.35, fm_tine=0.15,
    gain_db=-4.0, reverb_send=0.2,
))
_register(_def(
    "keys_organ_drawbar", "拉杆风琴", "keys", "additive", "C2", "C7", 16,
    "8 组 drawbar 谐波，持续音",
    attack=0.01, decay=0.05, sustain=1.0, release=0.12,
    partials=16, slope=0.9, brightness=0.9,
    vibrato_rate=5.5, vibrato_depth=4.0,
    gain_db=-6.0, reverb_send=0.18,
))
_register(_def(
    "keys_harpsichord", "羽管键琴", "keys", "karplus", "C2", "C7", 6,
    "短促拨弦 + 明亮拨片噪声",
    attack=0.002, decay=1.2, sustain=0.0, release=0.18,
    ks_damp=0.9955, ks_bright=0.8, pick_noise=0.12,
    gain_db=-4.0, reverb_send=0.2,
))
_register(_def(
    "keys_celesta", "钢片琴", "keys", "fm", "C3", "C8", 8,
    "高 ratio FM 金属音，长衰减",
    pedal_release=2.0,
    attack=0.002, decay=2.6, sustain=0.0, release=0.5,
    fm_ratio=3.5, fm_index=2.6, fm_tau=0.55,
    gain_db=-5.0, reverb_send=0.3,
))
_register(_def(
    "keys_music_box", "八音盒", "keys", "additive", "C4", "C8", 10,
    "非谐分音、极短起音、清脆衰减",
    attack=0.001, decay=1.6, sustain=0.0, release=0.4,
    partials=6, inharmonicity=0.02, slope=1.6, partial_decay=1.2,
    brightness=1.3, gain_db=-4.0, reverb_send=0.3,
))

# ---------------- 拨弦 pluck ----------------

_register(_def(
    "pluck_guitar_nylon", "尼龙吉他", "pluck", "karplus", "E2", "E6", 24,
    "Karplus-Strong，柔和低通",
    attack=0.002, decay=1.6, sustain=0.0, release=0.25,
    ks_damp=0.996, ks_bright=0.45, pick_noise=0.05,
    gain_db=-4.0, reverb_send=0.18,
))
_register(_def(
    "pluck_guitar_steel", "钢弦吉他", "pluck", "karplus", "E2", "E6", 25,
    "明亮钢弦，带拨片噪声",
    attack=0.001, decay=1.8, sustain=0.0, release=0.25,
    ks_damp=0.9975, ks_bright=0.75, pick_noise=0.1,
    gain_db=-3.5, reverb_send=0.16,
))
_register(_def(
    "pluck_guitar_electric", "电吉他(清音)", "pluck", "karplus", "E2", "E6", 27,
    "KS + 中频峰 + 轻微过载",
    attack=0.001, decay=1.9, sustain=0.0, release=0.2,
    ks_damp=0.997, ks_bright=0.65, pick_noise=0.04,
    filter_cutoff=4200.0, filter_q=1.1, brightness=1.1,
    gain_db=-5.0, reverb_send=0.14,
))
_register(_def(
    "pluck_bass_electric", "电贝斯", "pluck", "karplus", "E1", "E4", 33,
    "KS 低频 + 正弦基频强化",
    attack=0.003, decay=1.5, sustain=0.05, release=0.2,
    ks_damp=0.9985, ks_bright=0.35, pick_noise=0.05,
    gain_db=-3.0, reverb_send=0.08,
))
_register(_def(
    "pluck_bass_synth", "合成贝斯", "pluck", "subtractive", "E1", "E4", 38,
    "锯齿 + 子振荡 + 低通包络",
    attack=0.004, decay=0.5, sustain=0.55, release=0.12,
    voices=2, detune_cents=0.0, brightness=0.9,
    filter_cutoff=900.0, filter_env=1400.0, filter_tau=0.12, filter_q=1.2,
    gain_db=-4.0, reverb_send=0.04,
))
_register(_def(
    "pluck_harp", "竖琴", "pluck", "karplus", "C2", "C7", 46,
    "长衰减、柔和拨弦",
    attack=0.002, decay=2.8, sustain=0.0, release=0.5,
    ks_damp=0.999, ks_bright=0.55, pick_noise=0.03,
    gain_db=-4.5, reverb_send=0.3,
))
_register(_def(
    "pluck_banjo", "班卓琴", "pluck", "karplus", "D3", "A5", 105,
    "极短、明亮、金属环",
    attack=0.001, decay=0.8, sustain=0.0, release=0.12,
    ks_damp=0.995, ks_bright=0.95, pick_noise=0.14,
    gain_db=-4.5, reverb_send=0.14,
))

# ---------------- 弓弦 bowed ----------------

_register(_def(
    "bowed_violin", "小提琴", "bowed", "formant", "G3", "E7", 40,
    "锯齿 + 三组共振峰 + 延迟颤音",
    attack=0.06, decay=0.15, sustain=0.85, release=0.22,
    formants=(500.0, 1200.0, 2800.0), formant_gains=(1.0, 0.6, 0.35),
    noise=0.05, noise_band=(3000.0, 8000.0),
    vibrato_rate=5.2, vibrato_depth=18.0, vibrato_delay=0.12,
    gain_db=-6.0, reverb_send=0.28,
))
_register(_def(
    "bowed_viola", "中提琴", "bowed", "formant", "C3", "C6", 41,
    "共振峰下移，音色更暗",
    attack=0.07, decay=0.2, sustain=0.85, release=0.24,
    formants=(430.0, 1020.0, 2400.0), formant_gains=(1.0, 0.55, 0.3),
    noise=0.05, noise_band=(2500.0, 7000.0),
    vibrato_rate=4.8, vibrato_depth=16.0,
    gain_db=-6.0, reverb_send=0.28,
))
_register(_def(
    "bowed_cello", "大提琴", "bowed", "formant", "C2", "C5", 42,
    "低频共振峰，弓噪明显",
    attack=0.08, decay=0.2, sustain=0.85, release=0.28,
    formants=(300.0, 800.0, 2000.0), formant_gains=(1.0, 0.55, 0.3),
    noise=0.06, noise_band=(2000.0, 6000.0),
    vibrato_rate=4.6, vibrato_depth=13.0,
    gain_db=-5.0, reverb_send=0.26,
))
_register(_def(
    "bowed_contrabass", "低音提琴", "bowed", "formant", "E1", "G3", 43,
    "厚重低频，慢起音",
    attack=0.1, decay=0.25, sustain=0.8, release=0.3,
    formants=(200.0, 560.0, 1500.0), formant_gains=(1.0, 0.5, 0.25),
    noise=0.06, noise_band=(1500.0, 4500.0),
    vibrato_rate=4.0, vibrato_depth=9.0,
    gain_db=-4.0, reverb_send=0.2,
))
_register(_def(
    "bowed_strings_ensemble", "弦乐合奏", "bowed", "combo", "C2", "C7", 48,
    "6 声部失谐 + 慢起音，铺底首选",
    attack=0.18, decay=0.3, sustain=0.9, release=0.6,
    voices=6, detune_cents=8.0,
    formants=(400.0, 1000.0, 2500.0), formant_gains=(1.0, 0.5, 0.3),
    noise=0.035,
    filter_cutoff=5200.0, filter_q=0.7,
    vibrato_rate=4.2, vibrato_depth=7.0,
    gain_db=-9.0, reverb_send=0.4,
))

# ---------------- 铜管 brass ----------------

_register(_def(
    "brass_trumpet", "小号", "brass", "subtractive", "E3", "C6", 56,
    "锯齿 + 起音音高上滑 + 亮滤波包络",
    attack=0.03, decay=0.18, sustain=0.8, release=0.16,
    voices=2, detune_cents=4.0,
    filter_cutoff=1400.0, filter_env=2400.0, filter_tau=0.14, filter_q=1.0,
    pitch_drop=-20.0, pitch_drop_tau=0.04,
    gain_db=-7.0, reverb_send=0.24,
))
_register(_def(
    "brass_trombone", "长号", "brass", "subtractive", "E2", "A4", 57,
    "低八度、滤波开合更慢",
    attack=0.045, decay=0.22, sustain=0.82, release=0.2,
    voices=2, detune_cents=3.0,
    filter_cutoff=900.0, filter_env=1600.0, filter_tau=0.2, filter_q=0.9,
    pitch_drop=-15.0,
    gain_db=-6.0, reverb_send=0.26,
))
_register(_def(
    "brass_horn", "圆号", "brass", "subtractive", "B1", "F5", 60,
    "柔和、中频突出",
    attack=0.05, decay=0.2, sustain=0.85, release=0.25,
    voices=2, detune_cents=3.0, brightness=0.85,
    filter_cutoff=1100.0, filter_env=1200.0, filter_tau=0.22, filter_q=0.8,
    gain_db=-7.0, reverb_send=0.3,
))
_register(_def(
    "brass_section", "铜管组", "brass", "combo", "E2", "C6", 61,
    "3 声部失谐 + 微延迟起音",
    attack=0.06, decay=0.25, sustain=0.8, release=0.3,
    voices=3, detune_cents=6.0,
    filter_cutoff=1200.0, filter_env=1800.0, filter_tau=0.18,
    gain_db=-9.0, reverb_send=0.34,
))

# ---------------- 木管 woodwind ----------------

_register(_def(
    "wood_flute", "长笛", "woodwind", "combo", "C4", "C7", 73,
    "正弦为主 + 气噪 + 轻颤音",
    attack=0.04, decay=0.12, sustain=0.9, release=0.16,
    noise=0.07, noise_band=(2000.0, 6000.0),
    filter_cutoff=4200.0, filter_q=0.7,
    vibrato_rate=5.0, vibrato_depth=10.0,
    gain_db=-7.0, reverb_send=0.3,
))
_register(_def(
    "wood_clarinet", "单簧管", "woodwind", "additive", "D3", "C7", 71,
    "奇次谐波为主，中空感",
    attack=0.035, decay=0.12, sustain=0.88, release=0.16,
    partials=9, slope=1.9, brightness=0.9,
    noise=0.02,
    gain_db=-7.0, reverb_send=0.26,
))
_register(_def(
    "wood_oboe", "双簧管", "woodwind", "formant", "C4", "F6", 68,
    "强第二共振峰，鼻音",
    attack=0.03, decay=0.1, sustain=0.88, release=0.16,
    formants=(650.0, 1700.0, 3000.0), formant_gains=(1.0, 0.9, 0.35),
    noise=0.045, noise_band=(2500.0, 7000.0),
    vibrato_rate=5.4, vibrato_depth=12.0,
    gain_db=-8.0, reverb_send=0.26,
))
_register(_def(
    "wood_bassoon", "巴松", "woodwind", "formant", "Bb1", "E5", 70,
    "低频共振峰 + 簧片噪声",
    attack=0.045, decay=0.15, sustain=0.85, release=0.2,
    formants=(300.0, 900.0, 2200.0), formant_gains=(1.0, 0.65, 0.3),
    noise=0.04, noise_band=(1200.0, 4000.0),
    gain_db=-6.0, reverb_send=0.24,
))
_register(_def(
    "wood_sax_alto", "中音萨克斯", "woodwind", "formant", "Bb3", "F#6", 65,
    "锯齿 + 双共振峰 + 气噪",
    attack=0.025, decay=0.12, sustain=0.86, release=0.18,
    formants=(600.0, 1500.0, 2600.0), formant_gains=(1.0, 0.7, 0.4),
    noise=0.05, noise_band=(2200.0, 6500.0),
    vibrato_rate=5.6, vibrato_depth=14.0,
    gain_db=-7.5, reverb_send=0.26,
))

# ---------------- 打击 percussion ----------------

_register(_def(
    "perc_marimba", "马林巴", "percussion", "additive", "C3", "C7", 12,
    "非谐分音 (1,4,9.2)，柔和槌击",
    attack=0.002, decay=0.9, sustain=0.0, release=0.3,
    partials=4, inharmonicity=0.18, slope=1.8, partial_decay=0.9,
    noise=0.05, noise_band=(800.0, 2600.0),
    gain_db=-4.0, reverb_send=0.24,
))
_register(_def(
    "perc_xylophone", "木琴", "percussion", "additive", "F4", "C8", 13,
    "高次分音、短衰减、木质敲击",
    attack=0.001, decay=0.55, sustain=0.0, release=0.2,
    partials=5, inharmonicity=0.35, slope=1.9, partial_decay=0.55,
    noise=0.07, noise_band=(1500.0, 5000.0),
    gain_db=-5.0, reverb_send=0.2,
))
_register(_def(
    "perc_glockenspiel", "钟琴", "percussion", "additive", "G5", "C8", 9,
    "高频金属分音，长衰减",
    attack=0.001, decay=1.8, sustain=0.0, release=0.5,
    partials=6, inharmonicity=0.09, slope=1.5, partial_decay=1.4,
    brightness=1.4, gain_db=-6.0, reverb_send=0.32,
))
_register(_def(
    "perc_tubular_bells", "管钟", "percussion", "additive", "C3", "F5", 14,
    "强非谐、4 秒衰减、拍频颤音",
    attack=0.003, decay=4.0, sustain=0.0, release=1.2,
    partials=7, inharmonicity=0.06, slope=1.4, partial_decay=3.2,
    detune_cents=2.0, gain_db=-7.0, reverb_send=0.4,
))
_register(_def(
    "perc_timpani", "定音鼓", "percussion", "combo", "D2", "A3", 47,
    "膜振动 + 噪声击打 + 音高微降",
    attack=0.002, decay=1.6, sustain=0.0, release=0.4,
    partials=5, inharmonicity=0.05, slope=1.5, partial_decay=1.3,
    noise=0.25, noise_band=(200.0, 1800.0),
    pitch_drop=30.0, pitch_drop_tau=0.06,
    gain_db=-4.0, reverb_send=0.32,
))
_register(_def(
    "perc_shaker", "沙锤", "percussion", "noise", "C4", "C4", 82,
    "高通噪声 + 快速包络",
    attack=0.004, decay=0.12, sustain=0.0, release=0.08,
    noise=0.9, noise_band=(5000.0, 12000.0),
    gain_db=-10.0, reverb_send=0.12,
))
_register(_def(
    "perc_congas", "康加鼓", "percussion", "combo", "C2", "C3", 62,
    "膜振动 + 手掌击打噪声",
    attack=0.002, decay=0.5, sustain=0.0, release=0.2,
    partials=3, inharmonicity=0.12, slope=1.6, partial_decay=0.5,
    noise=0.18, noise_band=(600.0, 3000.0),
    pitch_drop=40.0, pitch_drop_tau=0.03,
    gain_db=-6.0, reverb_send=0.18,
))
_register(_def(
    "perc_taiko", "太鼓", "percussion", "combo", "C1", "C3", 116,
    "低频冲击 + 鼓皮噪声",
    attack=0.002, decay=1.2, sustain=0.0, release=0.3,
    partials=4, inharmonicity=0.03, slope=1.6, partial_decay=1.0,
    noise=0.3, noise_band=(150.0, 1200.0),
    pitch_drop=60.0, pitch_drop_tau=0.05,
    gain_db=-3.0, reverb_send=0.26,
))

# ---------------- 合成 synth ----------------

_register(_def(
    "synth_lead_saw", "锯齿主音", "synth", "subtractive", "C2", "C7", 81,
    "双锯齿失谐 + 低通包络",
    attack=0.01, decay=0.15, sustain=0.75, release=0.15,
    voices=2, detune_cents=7.0,
    filter_cutoff=1800.0, filter_env=2600.0, filter_tau=0.18, filter_q=1.4,
    gain_db=-8.0, reverb_send=0.22,
))
_register(_def(
    "synth_pad_warm", "温暖铺底", "synth", "combo", "C2", "C6", 89,
    "3 层失谐锯齿 + 慢起音 + 合唱",
    attack=0.35, decay=0.4, sustain=0.85, release=0.9,
    voices=6, detune_cents=9.0,
    filter_cutoff=1600.0, filter_q=0.7,
    gain_db=-11.0, reverb_send=0.45,
))
_register(_def(
    "synth_pluck", "合成拨弦", "synth", "subtractive", "C3", "C7", 84,
    "快衰减滤波包络",
    attack=0.002, decay=0.28, sustain=0.0, release=0.14,
    voices=2, detune_cents=5.0,
    filter_cutoff=600.0, filter_env=4200.0, filter_tau=0.1, filter_q=1.6,
    gain_db=-7.0, reverb_send=0.22,
))
_register(_def(
    "synth_choir", "人声合唱", "synth", "formant", "C3", "C6", 52,
    "元音 /a/ 共振峰 + 慢起音 + 失谐",
    attack=0.22, decay=0.3, sustain=0.88, release=0.5,
    formants=(800.0, 1150.0, 2900.0), formant_gains=(1.0, 0.5, 0.25),
    voices=4, detune_cents=6.0,
    vibrato_rate=4.4, vibrato_depth=4.0,
    gain_db=-10.0, reverb_send=0.42,
))
_register(_def(
    "synth_bell_fm", "FM 钟声", "synth", "fm", "C3", "C7", 14,
    "ratio=3.01，index 衰减，金属长尾",
    attack=0.002, decay=2.8, sustain=0.0, release=0.8,
    fm_ratio=3.01, fm_index=5.0, fm_tau=1.2,
    gain_db=-8.0, reverb_send=0.38,
))

# ---------------- 鼓组 drum ----------------

_register(_def(
    "drum_kit_standard", "标准鼓组", "drum", "drum", "C1", "C6", 0,
    "14 件鼓件，音符使用键名（kick/snare/hihat_closed…）",
    attack=0.001, decay=0.4, sustain=0.0, release=0.1,
    gain_db=-2.0, reverb_send=0.12,
))

TOTAL_INSTRUMENTS = len(PRESETS)

assert TOTAL_INSTRUMENTS == 42, f"乐器数量应为 42，当前 {TOTAL_INSTRUMENTS}"
