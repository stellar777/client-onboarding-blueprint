"""Step 01 — Create client repo from template.

Reads: ctx.company_name, env CLIENT_REPO_TEMPLATE, CLIENT_REPO_PREFIX, TEMPLATE_REPO_OWNER
Writes: creates and pushes a new GitHub repo from the template
Cost: none (GitHub API)
Skip-condition: SKIP_REPO_STEP=true in environment
"""
from __future__ import annotations

import os
import re
import sys
import urllib.request
import json
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from pipeline._helpers import (
    PROJECT_ROOT,
    load_env,
)
from pipeline.lib.create_client_repo import create_repo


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


def step(client_id: str, ctx: dict, dry_run: bool = False, auto: bool = False) -> bool:
    """Step entrypoint called by orchestrate.py."""
    if os.environ.get("SKIP_REPO_STEP", "").lower() in ("true", "1", "yes"):
        print("  [SKIP] step_01_repo — SKIP_REPO_STEP=true; skipping client repo creation.")
        return True

    company = ctx["company_name"]
    slug = _slugify(company)
    # CLIENT_REPO_PREFIX: env var prepended to the slug to form the repo name.
    repo_prefix = os.environ.get("CLIENT_REPO_PREFIX", "client-")
    repo_name = f"{repo_prefix}{slug}"
    repo_owner = os.environ.get("TEMPLATE_REPO_OWNER", "")

    if not auto:
        resp = _ask(f"Repo will be '{repo_owner}/{repo_name}'. Confirm? (y/n)")
        if resp.lower() == "n":
            return False

    # Skip if repo already exists locally
    target_dir = PROJECT_ROOT.parent / repo_name
    if target_dir.exists() and (target_dir / ".git").exists():
        print(f"  Repo already exists at {target_dir}. Skipping clone.")
        return True

    if dry_run:
        print(f"  [DRY RUN] Would create repo '{repo_owner}/{repo_name}' from template.")
        return True

    try:
        url = create_repo(client_id, dry_run)
        _discord_notify(
            f"Client repo created and pushed.",
            f"New Client Repo — {company}",
            fields=[
                {"name": "Repo", "value": f"[{repo_owner}/{repo_name}]({url})", "inline": True},
                {"name": "Local", "value": f"`{target_dir}`", "inline": True},
            ],
        )
        return True
    except Exception as e:
        print(f"  ERROR creating repo: {e}")
        return False
