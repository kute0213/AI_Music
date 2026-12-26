"""把 MIDI 文件（.mid）转换成可直接导入的 score/v1 JSON。

用法：
    python scripts/midi_to_score.py rush_e.mid
    python scripts/midi_to_score.py rush_e.mid -o scripts/rush_e.json --title "曲名"
    python scripts/midi_to_score.py rush_e.mid --quantize 0.25

说明：
- 默认不量化，按 MIDI 原始时值还原（误差仅来自 MIDI 的整数 tick）。
- 只读取音符、通道、音色（program change）、速度与拍号，不处理控制器/弯音。
- 速度取第一个 tempo 事件；中途变速会提示（本软件单速度）。
- 第 10 通道（index 9）按鼓组处理。
- 支持格式 0/1/2 的 MIDI 文件，纯标准库实现，无需额外依赖。
- 也可以直接在软件的“项目库 → 导入”选择 .mid 文件，效果一致。
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.audio.midi_reader import build_score, parse_midi_bytes  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description="MIDI 转黑白乐坊 score/v1 JSON")
    parser.add_argument("midi", help="输入 .mid 文件")
    parser.add_argument("-o", "--output", help="输出 JSON 路径（默认与输入同名）")
    parser.add_argument("--title", help="项目标题（默认用 MIDI 文件名）")
    parser.add_argument(
        "--quantize",
        type=float,
        default=0.0,
        help="量化网格（拍，0 表示不量化、保持 MIDI 原始时值；需要对网格可设 0.25）",
    )
    args = parser.parse_args()

    source = Path(args.midi).expanduser()
    if not source.exists():
        raise SystemExit(f"文件不存在: {source}")
    parsed = parse_midi_bytes(source.read_bytes())
    title = args.title or source.stem
    score = build_score(parsed, title, args.quantize)

    target = Path(args.output) if args.output else source.with_suffix(".json")
    target.write_text(json.dumps(score, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

    notes = sum(len(track["notes"]) for track in score["tracks"])
    print(f"已生成 {target}（{target.stat().st_size / 1024:.1f} KB）")
    print(
        f"{score['settings']['tempo']} BPM · {score['settings']['bars']} 小节 · "
        f"{len(score['tracks'])} 轨 · {notes} 音符"
    )
    if parsed["tempo_changes"] > 1:
        print(
            f"提示：MIDI 中有 {parsed['tempo_changes'] - 1} 次变速，已统一使用第一段速度",
            file=sys.stderr,
        )


if __name__ == "__main__":
    main()
