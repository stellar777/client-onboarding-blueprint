"""Step 09 — Draft personalized kickoff email.

Reads: ctx (full client context)
Writes: onboarding.kickoff_email, .tmp/kickoff_emails/{slug}_kickoff.md
Cost: ~$0.10-$0.30 (one Sonnet call)
Skip-condition: none
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from pipeline._helpers import (
    PROJECT_ROOT,
    call_sonnet,
    fmt_context,
    update_onboarding_field,
)
from pipeline._prompt_loader import load_prompt, render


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
    if dry_run:
        print("  [DRY RUN] Would draft a personalized kickoff email via Sonnet.")
        return True

    company = ctx["company_name"]
    ob = ctx.get("onboarding") or {}
    contact_name = ob.get("contact_name", "there")

    prompt = load_prompt("kickoff_email.prompt.md")
    system = prompt["system"]
    user = render(
        prompt["user"],
        company=company,
        contact_name=contact_name,
        context=fmt_context(ctx),
    )

    email = call_sonnet(system, user, max_tokens=1500)

    print(f"\n  --- Kickoff Email Draft ---\n{email}\n")

    if not dry_run:
        try:
            update_onboarding_field(client_id, "kickoff_email", email)
            print("  Saved kickoff email to Supabase.")
        except Exception as e:
            print(f"  WARNING: Could not save to Supabase: {e}")

        # Also save to file
        slug = _slugify(company)
        out_dir = PROJECT_ROOT / ".tmp" / "kickoff_emails"
        out_dir.mkdir(parents=True, exist_ok=True)
        out_path = out_dir / f"{slug}_kickoff.md"
        out_path.write_text(email, encoding="utf-8")
        print(f"  Saved to: {out_path}")

    if not auto:
        resp = _ask("Approve kickoff email? (y/n)")
        if resp.lower() == "n":
            return False

    return True
