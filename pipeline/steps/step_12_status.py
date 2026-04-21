"""Step 12 — Update onboarding pipeline status to 'ready'.

Reads: ctx.company_name
Writes: onboarding.status = 'ready'
Cost: none
Skip-condition: dry_run (no DB write)
"""
from __future__ import annotations

import os
import sys
import json
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from pipeline._helpers import load_env, update_onboarding_status


def _discord_notify(message: str, title: str = "Onboarding Pipeline", fields: list | None = None, color: int = 0x5865F2):
    try:
        load_env()
        url = os.environ.get("DISCORD_ALERTS_WEBHOOK_URL") or os.environ.get("DISCORD_WEBHOOK_URL")
        if not url:
            return
        embed = {"title": title, "description": message, "color": color}
        if fields:
            embed["fields"] = fields
        payload = json.dumps({"embeds": [embed]}).encode()
        req = urllib.request.Request(url, data=payload, headers={"Content-Type": "application/json", "User-Agent": "OnboardingBlueprint/1.0"})
        urllib.request.urlopen(req, timeout=5)
    except Exception:
        pass


def step(client_id: str, ctx: dict, dry_run: bool = False, auto: bool = False) -> bool:
    """Step entrypoint called by orchestrate.py."""
    if dry_run:
        print("  [DRY RUN] Would set status to 'ready'")
        return True

    try:
        update_onboarding_status(client_id, "ready")
        print(f"  Pipeline status → ready")
        _discord_notify(
            f"Client onboarding complete. Status: **ready**",
            f"Pipeline Complete — {ctx['company_name']}",
        )
        return True
    except Exception as e:
        print(f"  ERROR updating status: {e}")
        return False
