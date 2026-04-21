"""Step 03 — Analyze call transcript (if available).

Reads: knowledge/call_transcript.{txt,vtt} or slug-specific transcript
Writes: onboarding.transcript_summary via analyze_transcript
Cost: ~$0.10-$0.30 (one LLM call)
Skip-condition: no transcript file found and not provided interactively
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from pipeline._helpers import PROJECT_ROOT
from pipeline.lib.analyze_call_transcript import analyze_transcript


def _slugify(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def _ask(prompt: str) -> str:
    try:
        return input(f"\n  >> {prompt}: ").strip()
    except (EOFError, KeyboardInterrupt):
        print("\n  Cancelled.")
        sys.exit(0)


def step(client_id: str, ctx: dict, dry_run: bool = False, auto: bool = False) -> bool:
    """Step entrypoint called by orchestrate.py."""
    slug = _slugify(ctx["company_name"])
    candidates = [
        PROJECT_ROOT / "knowledge" / "call_transcript.txt",
        PROJECT_ROOT / "knowledge" / "call_transcript.vtt",
        PROJECT_ROOT / "knowledge" / f"{slug}_call.txt",
        PROJECT_ROOT / "knowledge" / f"{slug}_call.vtt",
    ]
    found = next((str(p) for p in candidates if p.exists()), None)

    if not found:
        if auto:
            print("  No transcript found — skipping (auto mode).")
            return True
        resp = _ask("No call transcript found. Enter file path, or 'skip'")
        if not resp or resp.lower() == "skip":
            print("  Skipping transcript analysis.")
            return True
        if not Path(resp).exists():
            print(f"  File not found: {resp}. Skipping.")
            return True
        found = resp

    print(f"  Transcript: {found}")
    analyze_transcript(client_id, found, dry_run)
    return True
