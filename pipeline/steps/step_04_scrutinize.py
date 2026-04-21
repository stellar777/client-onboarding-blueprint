"""Step 04 — Scrutinize OB form.

Reads: onboarding.form_data
Writes: onboarding.scrutiny_report, onboarding.followup_questions via scrutinize
Cost: ~$0.20-$0.50 (5 Sonnet calls)
Skip-condition: none
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from pipeline.lib.scrutinize_ob_form import scrutinize


def _ask(prompt: str) -> str:
    try:
        return input(f"\n  >> {prompt}: ").strip()
    except (EOFError, KeyboardInterrupt):
        print("\n  Cancelled.")
        sys.exit(0)


def step(client_id: str, ctx: dict, dry_run: bool = False, auto: bool = False) -> bool:
    """Step entrypoint called by orchestrate.py."""
    if dry_run:
        print("  [DRY RUN] Would run 5 LLM calls to scrutinize the onboarding form for gaps.")
        return True
    result = scrutinize(client_id, dry_run)

    if not auto:
        qs = result.get("followup_questions", "")
        preview = qs[:600] + ("..." if len(qs) > 600 else "")
        print(f"\n  --- Follow-up Questions Preview ---\n{preview}")
        resp = _ask("Review complete? Continue? (y/n)")
        if resp.lower() == "n":
            return False
    return True
