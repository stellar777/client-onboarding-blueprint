"""Step 07 — Generate & score offers.

Reads: ctx (full client context)
Writes: client_offers table via run_offer_generator
Cost: ~$0.50-$2.00 (multiple LLM generations + scoring)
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
from pipeline.lib.offer_generator import run_offer_generator


def _ask(prompt: str) -> str:
    try:
        return input(f"\n  >> {prompt}: ").strip()
    except (EOFError, KeyboardInterrupt):
        print("\n  Cancelled.")
        sys.exit(0)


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
        print("  [DRY RUN] Would generate and score 10-20 offers (multi-step LLM).")
        return True
    offers = run_offer_generator(client_id, dry_run)

    if not auto and offers:
        print("\n  --- Top 5 Offers ---")
        for o in offers[:5]:
            print(f"    #{o['rank']} [{o.get('tier','?'):>7}] {o.get('name','Untitled')}")
        resp = _ask("Approve offers for testing? (y/n)")
        if resp.lower() == "n":
            print("  Offers not approved. Re-run --step 07_offers to regenerate.")
            return False

    top = offers[0]["name"] if offers else "none"
    _discord_notify(
        f"Generated {len(offers)} offers. Top: {top}",
        f"Offers — {ctx['company_name']}",
    )
    return True
