#!/usr/bin/env python3
"""
srt_tool.py

Convert .srt subtitles between arbitrary frame rates, shift all subtitles
forward/backward by a floating-point number of seconds, and optionally
remove entries with empty text.

Primary timing modes (mutually exclusive):
  1) FPS conversion:
       python srt_tool.py input.srt output.srt --from-fps 24 --to-fps 25

  2) Time shift:
       python srt_tool.py input.srt output.srt --shift-seconds 1.25
       python srt_tool.py input.srt output.srt --shift-seconds -2.4

Optional cleanup mode:
  3) Clean empty entries (can be used alone or together with one timing mode):
      python srt_tool.py input.srt output.srt --clean
      python srt_tool.py input.srt output.srt --shift-seconds 1.25 --clean

Notes:
- You may use either FPS conversion OR shifting in one run, but not both.
- --clean can be used alone or together with one timing mode.
- Negative shifted timestamps are clamped to 00:00:00,000.
- Cleaning removes entries whose text is empty or contains only spaces/tabs,
  and then renumbers remaining entries.
- Formatting and subtitle text are preserved as much as possible.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path


TIME_RE = re.compile(
    r"^(?P<start>\d{2}:\d{2}:\d{2},\d{3}) --> (?P<end>\d{2}:\d{2}:\d{2},\d{3})(?P<tail>.*)$"
)


def parse_timecode(tc: str) -> int:
    """Convert SRT timecode HH:MM:SS,mmm to integer milliseconds."""
    m = re.match(r"^(\d{2}):(\d{2}):(\d{2}),(\d{3})$", tc)
    if not m:
        raise ValueError(f"Invalid timecode: {tc}")
    hh, mm, ss, ms = map(int, m.groups())
    return ((hh * 60 + mm) * 60 + ss) * 1000 + ms


def format_timecode(total_ms: int) -> str:
    """Convert integer milliseconds to SRT timecode HH:MM:SS,mmm."""
    total_ms = max(0, total_ms)
    hh = total_ms // 3_600_000
    total_ms %= 3_600_000
    mm = total_ms // 60_000
    total_ms %= 60_000
    ss = total_ms // 1_000
    ms = total_ms % 1_000
    return f"{hh:02d}:{mm:02d}:{ss:02d},{ms:03d}"


def transform_timestamp_line(
    line: str,
    *,
    scale: float | None = None,
    shift_ms: int | None = None,
) -> str:
    """
    Transform a single subtitle timing line.
    Exactly one of scale or shift_ms must be provided.
    """
    m = TIME_RE.match(line)
    if not m:
        return line

    start_ms = parse_timecode(m.group("start"))
    end_ms = parse_timecode(m.group("end"))

    if scale is not None:
        new_start = round(start_ms * scale)
        new_end = round(end_ms * scale)
    elif shift_ms is not None:
        new_start = start_ms + shift_ms
        new_end = end_ms + shift_ms
    else:
        raise ValueError("Either scale or shift_ms must be provided.")

    return (
        f"{format_timecode(new_start)} --> "
        f"{format_timecode(new_end)}"
        f"{m.group('tail')}"
    )


def split_srt_blocks(lines: list[str]) -> list[list[str]]:
    """Split raw SRT lines into blocks separated by blank lines."""
    blocks: list[list[str]] = []
    current: list[str] = []

    for line in lines:
        if line.strip() == "":
            if current:
                blocks.append(current)
                current = []
        else:
            current.append(line)

    if current:
        blocks.append(current)

    return blocks


def is_effectively_empty_text(text_lines: list[str]) -> bool:
    """Return True when subtitle text is empty or only spaces/tabs."""
    return not text_lines or all(re.fullmatch(r"[ \t]*", line) for line in text_lines)


def clean_and_renumber_entries(lines: list[str]) -> list[str]:
    """Remove empty subtitle entries and renumber remaining ones."""
    blocks = split_srt_blocks(lines)
    cleaned_blocks: list[list[str]] = []
    next_index = 1

    for block in blocks:
        timestamp_idx = next((i for i, line in enumerate(block) if TIME_RE.match(line)), None)

        if timestamp_idx is None:
            cleaned_blocks.append(block)
            continue

        text_lines = block[timestamp_idx + 1 :]
        if is_effectively_empty_text(text_lines):
            continue

        renumbered = block[:]
        if timestamp_idx > 0 and renumbered[timestamp_idx - 1].strip().isdigit():
            renumbered[timestamp_idx - 1] = str(next_index)
        elif timestamp_idx == 0:
            renumbered.insert(0, str(next_index))
        else:
            renumbered.insert(timestamp_idx, str(next_index))

        cleaned_blocks.append(renumbered)
        next_index += 1

    out_lines: list[str] = []
    for i, block in enumerate(cleaned_blocks):
        out_lines.extend(block)
        if i != len(cleaned_blocks) - 1:
            out_lines.append("")

    return out_lines


def process_srt(
    input_path: Path,
    output_path: Path,
    *,
    from_fps: float | None,
    to_fps: float | None,
    shift_seconds: float | None,
    clean: bool,
) -> None:
    fps_mode = from_fps is not None or to_fps is not None
    shift_mode = shift_seconds is not None

    if fps_mode and shift_mode:
        raise ValueError("Use either FPS conversion or time shifting, not both.")

    if not fps_mode and not shift_mode and not clean:
        raise ValueError(
            "You must specify --clean or one timing mode: --from-fps/--to-fps or --shift-seconds."
        )

    if fps_mode:
        if from_fps is None or to_fps is None:
            raise ValueError("FPS conversion requires both --from-fps and --to-fps.")
        if from_fps <= 0 or to_fps <= 0:
            raise ValueError("FPS values must be positive.")
        scale = from_fps / to_fps
        shift_ms = None
    elif shift_mode:
        scale = None
        shift_ms = round(shift_seconds * 1000)
    else:
        scale = None
        shift_ms = None

    text = input_path.read_text(encoding="utf-8-sig", errors="replace")
    lines = text.splitlines()

    if scale is not None or shift_ms is not None:
        out_lines = [
            transform_timestamp_line(line, scale=scale, shift_ms=shift_ms)
            for line in lines
        ]
    else:
        out_lines = lines

    if clean:
        out_lines = clean_and_renumber_entries(out_lines)

    output_path.write_text("\n".join(out_lines) + "\n", encoding="utf-8-sig")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Convert .srt timing, shift by seconds, and/or clean empty subtitle entries."
    )
    parser.add_argument("input_srt", type=Path, help="Input .srt file")
    parser.add_argument("output_srt", type=Path, help="Output .srt file")

    parser.add_argument("--from-fps", type=float, help="Original frame rate")
    parser.add_argument("--to-fps", type=float, help="Target frame rate")
    parser.add_argument(
        "--shift-seconds",
        type=float,
        help="Shift all subtitle timestamps by this many seconds (can be negative)",
    )
    parser.add_argument(
        "--clean",
        action="store_true",
        help="Remove entries with empty text (or only spaces/tabs) and renumber remaining entries",
    )

    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()

    try:
        process_srt(
            args.input_srt,
            args.output_srt,
            from_fps=args.from_fps,
            to_fps=args.to_fps,
            shift_seconds=args.shift_seconds,
            clean=args.clean,
        )
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1

    print(f"Wrote: {args.output_srt}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
