"""Step 06 — Foundational copy / voice research (STUB).

Ships as a stub so the pipeline runs end-to-end out of the box. Replace with
your voice-mining implementation (Reddit / review scraping / interviews).

Reads: ctx
Writes: onboarding.foundational_copy (jsonb)
Cost: $0 (stub)
Skip-condition: none
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from pipeline._helpers import update_onboarding_field


STUB_RESPONSE = {
    "voice_angles": [],
    "pain_quotes": [],
    "messaging_hooks": [],
    "_note": "This is a stub. Replace pipeline/steps/step_06_copy_research.py with your voice-mining implementation.",
}


def step(client_id: str, ctx: dict, dry_run: bool = False, auto: bool = False) -> bool:
    """Step entrypoint called by orchestrate.py."""
    print("  [STUB] step_06_copy_research — returning empty copy payload. Implement against your voice-mining tool.")
    if dry_run:
        return True
    try:
        update_onboarding_field(client_id, "foundational_copy", json.dumps(STUB_RESPONSE))
        return True
    except Exception as e:
        print(f"  ERROR writing stub foundational_copy: {e}")
        return False
