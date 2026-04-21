"""Step 02 — Intelligence sweep.

Reads: ctx.company_name, client_id
Writes: onboarding.intelligence (jsonb) via run_sweep
Cost: ~$0.50-$1.50 (multiple LLM agents)
Skip-condition: none
"""
from __future__ import annotations

import os
import sys
import json
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from pipeline._helpers import load_env
from pipeline.lib.client_intelligence_sweep import run_sweep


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
        print("  [DRY RUN] Would run 6 parallel intelligence agents (LinkedIn, website, news, competitors, social proof, DB assessment).")
        return True
    try:
        result = run_sweep(client_id, dry_run)
        succeeded = sum(1 for v in result.get("raw_results", {}).values()
                        if isinstance(v, dict) and v.get("status") == "ok")
        _discord_notify(
            f"Intelligence sweep complete: {succeeded}/6 agents succeeded",
            f"Intel — {ctx['company_name']}",
        )
        return True
    except Exception as e:
        print(f"  ERROR in intelligence sweep: {e}")
        return False
