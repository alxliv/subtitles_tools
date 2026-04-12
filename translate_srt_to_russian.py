#!/usr/bin/env python3
"""
Translate an SRT subtitle file from English to Russian using the OpenAI API,
while preserving subtitle numbers and timestamps exactly.

Input : subt_lucky.ENG(1).srt
Output: subt_lucky.RUS.srt

Requirements:
    pip install openai

Environment:
    set OPENAI_API_KEY=...    (Windows CMD)
    $env:OPENAI_API_KEY="..." (PowerShell)

Usage:
    python translate_srt_to_russian.py
"""

from __future__ import annotations

import os
import re
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import List

from openai import OpenAI


INPUT_FILE = Path(r"subt_lucky.ENG(1).srt")
OUTPUT_FILE = Path(r"subt_lucky.RUS.srt")

# You can change this to another text-capable OpenAI model if you prefer.
MODEL = "gpt-4o-mini"

# How many subtitle cues to send in one API request.
BATCH_SIZE = 80

# Separators chosen to be very unlikely to appear in subtitles.
CUE_SEP = "\n<<<CUE_BREAK_9f2e7c>>>>\n"
LINE_SEP = "<LB_9f2e7c>"

# Retry settings
MAX_RETRIES = 5
RETRY_SLEEP_SECONDS = 3


@dataclass
class Cue:
    index: str
    timestamp: str
    text_lines: List[str]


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


def batch_translate(client: OpenAI, texts: List[List[str]]) -> List[List[str]]:
    """
    Translate a batch of subtitle text blocks to Russian.
    Each subtitle cue may contain one or more text lines.

    We preserve cue boundaries with CUE_SEP and intra-cue line breaks with LINE_SEP.
    """
    encoded_items = []
    for lines in texts:
        encoded_items.append(LINE_SEP.join(lines))

    payload = CUE_SEP.join(encoded_items)

    prompt = f"""Translate the following English subtitle cues into natural Russian.

Rules:
1. Translate ONLY the subtitle text.
2. Keep the same number of subtitle cues.
3. Keep the same cue order.
4. Do NOT merge or split cues.
5. Preserve line breaks inside each cue by keeping the token {LINE_SEP} exactly where needed.
6. Separate cues using the exact token {CUE_SEP} and do not change it.
7. Do NOT add explanations, notes, quotes, numbering, or markdown.
8. Return only translated subtitle text.

Subtitle cues:
{payload}"""

    for attempt in range(1, MAX_RETRIES + 1):
        try:
            response = client.responses.create(
                model=MODEL,
                input=prompt,
            )

            output = (response.output_text or "").strip()

            parts = output.split(CUE_SEP)
            if len(parts) != len(texts):
                raise ValueError(
                    f"Model returned {len(parts)} cues, expected {len(texts)}."
                )

            translated: List[List[str]] = []
            for part in parts:
                translated.append(part.split(LINE_SEP) if part else [""])

            return translated

        except Exception as exc:
            if attempt < MAX_RETRIES:
                print(f"Retry {attempt}/{MAX_RETRIES} after error: {exc}")
                time.sleep(RETRY_SLEEP_SECONDS)
            else:
                raise RuntimeError(f"Translation failed after retries: {exc}") from exc

    raise RuntimeError("Translation failed unexpectedly.")


def main() -> int:
    api_key = os.environ.get("OPENAI_API_KEY")
    if not api_key:
        print("ERROR: OPENAI_API_KEY is not set.")
        return 1

    if not INPUT_FILE.exists():
        print(f"ERROR: Input file not found: {INPUT_FILE}")
        return 1

    content = INPUT_FILE.read_text(encoding="utf-8-sig")
    cues = parse_srt(content)

    if not cues:
        print("ERROR: No subtitle cues found.")
        return 1

    client = OpenAI(api_key=api_key)

    translated_cues: List[Cue] = []
    total = len(cues)

    for start in range(0, total, BATCH_SIZE):
        batch = cues[start:start + BATCH_SIZE]
        batch_texts = [cue.text_lines for cue in batch]

        print(f"Translating cues {start + 1}-{min(start + BATCH_SIZE, total)} of {total}...")
        translated_texts = batch_translate(client, batch_texts)

        for cue, translated_lines in zip(batch, translated_texts):
            translated_cues.append(
                Cue(
                    index=cue.index,
                    timestamp=cue.timestamp,
                    text_lines=translated_lines,
                )
            )

    OUTPUT_FILE.write_text(build_srt(translated_cues), encoding="utf-8")
    print(f"Done. Saved: {OUTPUT_FILE}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
