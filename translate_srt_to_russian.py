#!/usr/bin/env python3
"""
Translate an SRT subtitle file from English to Russian using the OpenAI API,
while preserving subtitle numbers and timestamps exactly.

Input : subt_lucky.ENG(1).srt
Output: subt_lucky.RUS.srt

Requirements:
    pip install openai

Environment:
    Option 1 (.env file in script directory):
        OPENAI_API_KEY=...
    Option 2 (shell environment):
        set OPENAI_API_KEY=...    (Windows CMD)
        $env:OPENAI_API_KEY="..." (PowerShell)

Usage:
    python translate_srt_to_russian.py <input_file.srt>
"""

from __future__ import annotations

import os
import json
import re
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import List

from openai import OpenAI


# You can change this to another text-capable OpenAI model if you prefer.
MODEL = "gpt-5.1"

# How many subtitle cues to send in one API request.
BATCH_SIZE = 40

# Retry settings
MAX_RETRIES = 3
RETRY_SLEEP_SECONDS = 3
ENV_FILE = Path(".env")


@dataclass
class Cue:
    index: str
    timestamp: str
    text_lines: List[str]


BRACKETED_LINE_RE = re.compile(r"^\s*\[.+\]\s*$")


def parse_srt(content: str) -> List[Cue]:
    """
    Parse .srt content into cues while preserving exact index and timestamp lines.
    """
    content = content.replace("\r\n", "\n").replace("\r", "\n").strip("\n")
    blocks = re.split(r"\n{2,}", content)

    cues: List[Cue] = []

    for block in blocks:
        lines = block.split("\n")
        if len(lines) < 2:
            continue

        index = lines[0]
        timestamp = lines[1]
        text_lines = lines[2:] if len(lines) > 2 else []

        cues.append(Cue(index=index, timestamp=timestamp, text_lines=text_lines))

    return cues


def build_srt(cues: List[Cue]) -> str:
    blocks = []
    for cue in cues:
        block_lines = [cue.index, cue.timestamp] + cue.text_lines
        blocks.append("\n".join(block_lines))
    return "\n\n".join(blocks) + "\n"


def is_bracketed_line(line: str) -> bool:
    """
    Return True for subtitle lines fully enclosed in [] (e.g. [MUSIC PLAYING]).
    """
    return bool(BRACKETED_LINE_RE.match(line))


def load_dotenv_file(env_path: Path) -> None:
    """
    Load key=value pairs from a .env file into os.environ if keys are not already set.
    Supports optional quotes and ignores blank/comment lines.
    """
    if not env_path.exists():
        return

    for raw_line in env_path.read_text(encoding="utf-8-sig").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue

        if "=" not in line:
            continue

        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()

        if not key:
            continue

        if (value.startswith('"') and value.endswith('"')) or (
            value.startswith("'") and value.endswith("'")
        ):
            value = value[1:-1]

        os.environ.setdefault(key, value)


def batch_translate(client: OpenAI, texts: List[str]) -> List[str]:
    """
    Translate a batch of subtitle lines to Russian.
    Each item in `texts` is one subtitle line.
    """
    # Send each line as {"id": N, "text": "..."} so the model must echo the ID.
    payload = json.dumps(
        [{"id": i + 1, "text": t} for i, t in enumerate(texts)],
        ensure_ascii=False,
    )

    prompt = f"""Translate the following JSON array of English subtitle lines into natural Russian.

Rules:
1. Return a JSON object with key "t" containing an array of exactly {len(texts)} objects.
2. Each object must have "id" (integer, unchanged from input) and "text" (Russian translation).
3. Lines enclosed in square brackets like [MUSIC PLAYING] must be kept EXACTLY unchanged.
4. Do NOT merge, split, add, or remove items. Every input id must appear in output.

Input:
{payload}"""

    from openai.types.responses import ResponseTextConfigParam
    text_config: ResponseTextConfigParam = {
        "format": {
            "type": "json_schema",
            "name": "translations",
            "strict": True,
            "schema": {
                "type": "object",
                "properties": {
                    "t": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "id":   {"type": "integer"},
                                "text": {"type": "string"},
                            },
                            "required": ["id", "text"],
                            "additionalProperties": False,
                        },
                    }
                },
                "required": ["t"],
                "additionalProperties": False,
            },
        }
    }

    for attempt in range(1, MAX_RETRIES + 1):
        try:
            response = client.responses.create(
                model=MODEL,
                input=prompt,
                text=text_config,
            )

            items = json.loads(response.output_text or "{}").get("t", [])
            id_map: dict[int, str] = {item["id"]: item["text"] for item in items}

            missing = [i + 1 for i in range(len(texts)) if (i + 1) not in id_map]
            if missing:
                raise ValueError(
                    f"Model missing IDs {missing} ({len(id_map)}/{len(texts)} returned)."
                )

            return [id_map[i + 1] for i in range(len(texts))]

        except Exception as exc:
            if attempt < MAX_RETRIES:
                print(f"Retry {attempt}/{MAX_RETRIES} after error: {exc}")
                time.sleep(RETRY_SLEEP_SECONDS)
            else:
                raise RuntimeError(f"Translation failed after retries: {exc}") from exc



def main() -> int:
    if len(sys.argv) ==1:
        print(f"Usage: python {sys.argv[0]} <input_file.srt>")
        input_file = Path("subt_lucky.srt")
    else:
        input_file = Path(sys.argv[1])

    output_file = Path(str(input_file.with_suffix("")) + ".RUS.srt")

    load_dotenv_file(ENV_FILE)

    api_key = os.environ.get("OPENAI_API_KEY")
    if not api_key:
        print("ERROR: OPENAI_API_KEY is not set (env var or .env file).")
        return 1

    if not input_file.exists():
        print(f"ERROR: Input file not found: {input_file}")
        return 1

    content = input_file.read_text(encoding="utf-8-sig")
    cues = parse_srt(content)

    if not cues:
        print("ERROR: No subtitle cues found.")
        return 1

    client = OpenAI(api_key=api_key)

    total = len(cues)
    # Open output file once (truncate/create) so each batch is appended immediately.
    with output_file.open("w", encoding="utf-8") as out_f:
        for start in range(0, total, BATCH_SIZE):
            batch = cues[start:start + BATCH_SIZE]
            # Collect ALL text lines (including bracketed) with their positions.
            all_lines: List[str] = []
            line_positions: List[tuple[int, int]] = []

            for cue_i, cue in enumerate(batch):
                for line_i, line in enumerate(cue.text_lines):
                    all_lines.append(line)
                    line_positions.append((cue_i, line_i))

            end = min(start + BATCH_SIZE, total)
            print(f"Translating cues {start + 1}-{end} of {total}...")
            translated_lines = batch_translate(client, all_lines) if all_lines else []

            batch_output = [Cue(index=cue.index, timestamp=cue.timestamp, text_lines=list(cue.text_lines)) for cue in batch]

            for (cue_i, line_i), translated_line in zip(line_positions, translated_lines):
                batch_output[cue_i].text_lines[line_i] = translated_line

            # Write this batch immediately so progress is preserved on failure.
            for i, cue in enumerate(batch_output):
                if start > 0 or i > 0:
                    out_f.write("\n\n")
                out_f.write("\n".join([cue.index, cue.timestamp] + cue.text_lines))
            out_f.flush()
            print(f"  -> Written cues {start + 1}-{end} to {output_file}")

    print(f"Done. Saved: {output_file}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
