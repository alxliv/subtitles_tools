# Subtitle Tools (SRT)

Utilities for working with `.srt` subtitle files:

- Convert subtitle timing between frame rates
- Shift subtitle timing forward/backward
- Remove empty subtitle entries and renumber cues
- Translate English subtitles to Russian using the OpenAI API

This repository currently provides two Python scripts:

- `srt_tool.py`
- `translate_srt_to_russian.py`

## Table of Contents

- [Overview](#overview)
- [Requirements](#requirements)
- [Setup](#setup)
- [Script 1: srt_tool.py](#script-1-srt_toolpy)
- [Script 2: translate_srt_to_russian.py](#script-2-translate_srt_to_russianpy)
- [Typical Workflows](#typical-workflows)
- [Troubleshooting](#troubleshooting)
- [Implementation Notes](#implementation-notes)

## Overview

### `srt_tool.py`

Performs local subtitle timing and cleanup operations.

Supported operations:

1. FPS conversion (example: 24 -> 25)
2. Global time shift in seconds (positive or negative)
3. Optional cleaning: remove empty subtitle entries and renumber
4. Optional case normalization: convert ALL-CAPS text to sentence case

Timing modes are mutually exclusive:

- Use FPS conversion OR time shift in one run
- `--clean` and `--normalize-case` can be combined with one timing mode or used alone

### `translate_srt_to_russian.py`

Translates subtitle text lines from English to Russian using OpenAI Responses API, while preserving cue indexes and timestamps.

Design points:

- Batches cues to reduce API calls
- Retries failed requests
- Writes translated output incrementally batch by batch

## Requirements

- Python 3.10+
- For translation script only:
  - OpenAI Python SDK (`openai`)
  - `OPENAI_API_KEY` set in environment or `.env`

## Setup

### 1) Create and activate a virtual environment

Windows PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

macOS/Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
```

### 2) Install dependencies

Only one external dependency is needed by the translator script:

```bash
pip install openai
```

(`srt_tool.py` uses only the Python standard library.)

### 3) Configure OpenAI API key (translation script)

Option A: environment variable

Windows PowerShell:

```powershell
$env:OPENAI_API_KEY="your_key_here"
```

Windows CMD:

```bat
set OPENAI_API_KEY=your_key_here
```

macOS/Linux:

```bash
export OPENAI_API_KEY="your_key_here"
```

Option B: `.env` file in repository root

```env
OPENAI_API_KEY=your_key_here
```

## Script 1: `srt_tool.py`

### Purpose

Transform subtitle timing and optionally clean empty entries.

### Command format

```bash
python srt_tool.py <input.srt> <output.srt> [options]
```

### Options

- `--from-fps <float>` original frame rate
- `--to-fps <float>` target frame rate
- `--shift-seconds <float>` shift all timestamps by seconds (negative allowed)
- `--clean` remove entries with empty/whitespace-only text and renumber remaining cues
- `--normalize-case` normalize cue text to sentence case (useful for ALL-CAPS subtitles)
- `--proper-word <WORD> [WORD ...]` or `--proper-words <WORD> [WORD ...]` force preferred capitalization for specific names/words during `--normalize-case`

### Valid mode combinations

- FPS conversion only
- Time shift only
- Clean only
- Normalize case only
- FPS conversion + clean
- Time shift + clean
- Normalize case + clean
- FPS conversion + normalize case
- Time shift + normalize case
- FPS conversion/time shift + normalize case + clean

Invalid combination:

- FPS conversion + time shift together (raises an error)

### Examples

Convert from 24 fps to 25 fps:

```bash
python srt_tool.py input.srt output.srt --from-fps 24 --to-fps 25
```

Shift subtitles by +1.25 seconds:

```bash
python srt_tool.py input.srt output.srt --shift-seconds 1.25
```

Shift subtitles by -2.4 seconds:

```bash
python srt_tool.py input.srt output.srt --shift-seconds -2.4
```

Clean empty entries only:

```bash
python srt_tool.py input.srt output.srt --clean
```

Shift and clean in one pass:

```bash
python srt_tool.py input.srt output.srt --shift-seconds 0.9 --clean
```

Normalize ALL-CAPS subtitle text to sentence case:

```bash
python srt_tool.py input.srt output.srt --normalize-case
```

Normalize case and force names to keep preferred capitalization:

```bash
python srt_tool.py input.srt output.srt --normalize-case --proper-word "John" --proper-word "Sarah"
```

Normalize case and pass a list of words in one option:

```bash
python srt_tool.py input.srt output.srt --normalize-case --proper-words John Sarah "New York"
```

### Behavior details

- Negative shifted timestamps are clamped to `00:00:00,000`.
- Non-timing lines are preserved.
- Empty subtitle entries are dropped only when `--clean` is used.
- Remaining entries are renumbered sequentially after cleaning.
- `--normalize-case` changes subtitle text lines only (indexes/timestamps are untouched).
- Sentence starts are capitalized automatically; title forms like `Mr`/`Dr` and common Russian honorifics are handled.
- For proper names, use either repeated flags (`--proper-word John --proper-word Sarah`) or list form (`--proper-words John Sarah`).
- Input is read as `utf-8-sig`; output is written as `utf-8-sig`.

## Script 2: `translate_srt_to_russian.py`

### Purpose

Translate subtitle text to Russian using OpenAI while preserving cue numbering and timing lines.

### Command format

```bash
python translate_srt_to_russian.py <input_file.srt>
```

If no input file is passed, the script prints usage and uses a default fallback file name:

- `subt_lucky.srt`

### Output file naming

Output is generated in the same folder with `.RUS.srt` suffix:

- `movie.srt` -> `movie.RUS.srt`

### Translation behavior

- Cues are parsed as:
  - line 1: index
  - line 2: timestamp
  - remaining lines: text
- Text lines are sent in batches to the model.
- Current defaults in source:
  - `MODEL = "gpt-5.1"`
  - `BATCH_SIZE = 40`
  - `MAX_RETRIES = 3`
  - `RETRY_SLEEP_SECONDS = 3`
- Prompt instructs model to keep bracketed lines like `[MUSIC PLAYING]` unchanged.
- Script writes translated cues incrementally per batch, so partial progress is saved if a later batch fails.

### Example

```bash
python translate_srt_to_russian.py The.Lucky.Ones.2008.srt
```

Expected output:

- `The.Lucky.Ones.2008.RUS.srt`

## Typical Workflows

### Workflow A: Translate then shift timing

1. Translate:

```bash
python translate_srt_to_russian.py movie.srt
```

2. Shift translated file by +0.7s:

```bash
python srt_tool.py movie.RUS.srt movie.RUS.shifted.srt --shift-seconds 0.7
```

### Workflow B: FPS convert and clean

```bash
python srt_tool.py raw.srt fixed.srt --from-fps 23.976 --to-fps 25 --clean
```

## Troubleshooting

### `ERROR: OPENAI_API_KEY is not set`

- Set `OPENAI_API_KEY` in your shell, or add it to `.env`.

### `ERROR: Input file not found`

- Check file path and current working directory.

### `ERROR: No subtitle cues found`

- Verify the file is valid SRT format (index, timestamp, text blocks separated by blank lines).

### Retries during translation

- Temporary API/network issues trigger automatic retries.
- If retries are exhausted, rerun the script; already written batches remain in output file.

### Invalid timing mode in `srt_tool.py`

- Do not combine `--from-fps/--to-fps` with `--shift-seconds` in one command.

## Implementation Notes

- `srt_tool.py` preserves non-timing lines and focuses on recognized timestamp lines.
- `translate_srt_to_russian.py` uses structured JSON output from the model to keep line ordering stable.
- The translator writes output as UTF-8 (without BOM), while `srt_tool.py` writes UTF-8 with BOM.

## Security Notes

- Never commit your real API key.
- Keep `.env` local and add it to `.gitignore` (already present in this repository).
