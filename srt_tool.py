#!/usr/bin/env python3
"""
srt_tool.py

Convert .srt subtitles between arbitrary frame rates OR shift all subtitles
forward/backward by a floating-point number of seconds.

Mutually exclusive modes:
  1) FPS conversion:
       python srt_tool.py input.srt output.srt --from-fps 24 --to-fps 25

  2) Time shift:
       python srt_tool.py input.srt output.srt --shift-seconds 1.25
       python srt_tool.py input.srt output.srt --shift-seconds -2.4

Notes:
- You may use either conversion OR shifting in one run, but not both.
- Negative shifted timestamps are clamped to 00:00:00,000.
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


def process_srt(
    input_path: Path,
    output_path: Path,
    *,
    from_fps: float | None,
    to_fps: float | None,
    shift_seconds: float | None,
) -> None:
    fps_mode = from_fps is not None or to_fps is not None
    shift_mode = shift_seconds is not None

    if fps_mode and shift_mode:
        raise ValueError("Use either FPS conversion or time shifting, not both.")

    if not fps_mode and not shift_mode:
        raise ValueError("You must specify either --from-fps/--to-fps or --shift-seconds.")

    if fps_mode:
        if from_fps is None or to_fps is None:
            raise ValueError("FPS conversion requires both --from-fps and --to-fps.")
        if from_fps <= 0 or to_fps <= 0:
            raise ValueError("FPS values must be positive.")
        scale = from_fps / to_fps
        shift_ms = None
    else:
        scale = None
        shift_ms = round(shift_seconds * 1000)

    text = input_path.read_text(encoding="utf-8-sig", errors="replace")
    lines = text.splitlines()

    out_lines = [
        transform_timestamp_line(line, scale=scale, shift_ms=shift_ms)
        for line in lines
    ]

    output_path.write_text("\n".join(out_lines) + "\n", encoding="utf-8-sig")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Convert .srt subtitle timing between frame rates OR shift by seconds."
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
        )
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1

    print(f"Wrote: {args.output_srt}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
