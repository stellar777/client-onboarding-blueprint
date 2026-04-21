"""Step 08 — Build campaign plan.

Reads: ctx (full client context)
Writes: .tmp/campaign_plans/{slug}_campaign_plan.md,
        .tmp/linkedin_content/{slug}/content_plan.md
Cost: ~$0.50-$1.50 (long-form plan generation)
Skip-condition: none
"""
from __future__ import annotations

import os
import re
import sys
import json
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from pipeline._helpers import PROJECT_ROOT, load_env
from pipeline.lib.build_campaign_plan import build_plan


def _slugify(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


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


def _save_linkedin_content(plan_text: str, slug: str):
    """Extract LinkedIn content plan section and save to .tmp/"""
    sections = re.split(r'(?=^## \d+\.)', plan_text, flags=re.MULTILINE)
    for section in sections:
        if '4.' in section[:10] and ('linkedin' in section[:80].lower() or 'content plan' in section[:80].lower()):
            out_dir = PROJECT_ROOT / ".tmp" / "linkedin_content" / slug
            out_dir.mkdir(parents=True, exist_ok=True)
            (out_dir / "content_plan.md").write_text(section, encoding="utf-8")
            print(f"  LinkedIn content plan -> {out_dir / 'content_plan.md'}")
            break


def step(client_id: str, ctx: dict, dry_run: bool = False, auto: bool = False) -> bool:
    """Step entrypoint called by orchestrate.py."""
    if dry_run:
        print("  [DRY RUN] Would build a multi-section campaign plan via Opus-class LLM.")
        return True
    slug = _slugify(ctx["company_name"])
    out_dir = PROJECT_ROOT / ".tmp" / "campaign_plans"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = str(out_dir / f"{slug}_campaign_plan.md")

    plan = build_plan(client_id, dry_run, out_path)

    _save_linkedin_content(plan, slug)

    if not auto:
        resp = _ask("Campaign plan generated. Approve? (y/n)")
        if resp.lower() == "n":
            return False

    _discord_notify(f"Campaign plan generated → `{out_path}`", f"Plan — {ctx['company_name']}")
    return True
