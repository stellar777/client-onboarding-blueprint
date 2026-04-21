"""Step 05 — ICP + strategy research (STUB).

Ships as a stub so the pipeline runs end-to-end out of the box. Replace with
your research implementation (Perplexity / Exa / Clay / custom).

Reads: onboarding.target_industries, clients.company_name
Writes: onboarding.icp_research (jsonb)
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
    "top_niches": [],
    "buyer_personas": [],
    "pain_points": [],
    "trigger_events": [],
    "_note": "This is a stub. Replace pipeline/steps/step_05_icp.py with your research implementation.",
}


def step(client_id: str, ctx: dict, dry_run: bool = False, auto: bool = False) -> bool:
    """Step entrypoint called by orchestrate.py."""
    print("  [STUB] step_05_icp — returning empty ICP payload. Implement against your research tool.")
    if dry_run:
        return True
    try:
        update_onboarding_field(client_id, "icp_research", json.dumps(STUB_RESPONSE))
        return True
    except Exception as e:
        print(f"  ERROR writing stub icp_research: {e}")
        return False
