"""Generate a client-facing campaign plan from all available client data.

Single Sonnet call renders a comprehensive markdown plan covering niches,
offers, copy templates, LinkedIn content strategy, and outbound flywheel + DMs.

Usage:
    python3 pipeline/lib/build_campaign_plan.py --client-id <uuid>
    python3 pipeline/lib/build_campaign_plan.py --client-id <uuid> --dry-run
    python3 pipeline/lib/build_campaign_plan.py --client-id <uuid> --output plan.md

Cost: ~$0.10 (1 Sonnet call, ~6K output tokens)
"""

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from pipeline._helpers import (
    load_client_context,
    call_sonnet,
    fmt_context,
    update_onboarding_field,
)
from pipeline._prompt_loader import load_prompt, render
from pipeline.lib._knowledge import CAMPAIGN_PLAN_FRAMEWORK, LINKEDIN_FRAMEWORKS


TOTAL_SECTIONS = 5


def _build_prompts(ctx: dict) -> tuple[str, str]:
    """Load the campaign-plan prompt from config and render with this client's data."""
    prompt = load_prompt("campaign_plan.prompt.md")

    system = render(
        prompt["system"],
        campaign_plan_framework=CAMPAIGN_PLAN_FRAMEWORK,
        linkedin_frameworks=LINKEDIN_FRAMEWORKS,
    )

    offers = ctx.get("offers") or []
    offers_block = ""
    if offers:
        offers_block = (
            "\n\n=== SCORED OFFERS (use these — do NOT invent new offers) ===\n"
            + json.dumps(offers, indent=2, default=str)
        )

    copy_research_block = ""
    if ctx.get("copy_research"):
        copy_research_block = (
            "\n\n=== COPY RESEARCH ===\n"
            + json.dumps(ctx["copy_research"], indent=2, default=str)
        )

    user = render(
        prompt["user"],
        context=fmt_context(ctx),
        offers_block=offers_block,
        copy_research_block=copy_research_block,
        total_sections=str(TOTAL_SECTIONS),
    )
    return system, user


def build_plan(client_id: str, dry_run: bool = False, output_path: str | None = None) -> str:
    print("Loading client context...")
    ctx = load_client_context(client_id)

    if not ctx.get("onboarding"):
        print(f"ERROR: No onboarding record found for client {client_id}")
        sys.exit(1)

    company = ctx.get("company_name", "Unknown")
    offers = ctx.get("offers") or []

    if not offers:
        print(f"WARNING: No offers found for {company}. Plan will skip offers section.")

    print(f"Generating campaign plan for: {company}...")
    system_prompt, user_prompt = _build_prompts(ctx)
    plan = call_sonnet(system_prompt, user_prompt, max_tokens=10000)

    sections = re.findall(r"^## ", plan, re.MULTILINE)
    words = len(plan.split())
    print(f"Done. {len(sections)} sections, {words} words.")

    if output_path:
        Path(output_path).parent.mkdir(parents=True, exist_ok=True)
        Path(output_path).write_text(plan, encoding="utf-8")
        print(f"Saved to: {output_path}")

    if not dry_run:
        try:
            update_onboarding_field(client_id, "campaign_plan", plan)
            print("Saved campaign_plan to DB.")
        except Exception as e:
            print(f"WARNING: Failed to save to DB: {e}")

    print()
    print(plan)
    return plan


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Generate a campaign plan from client data (1 Sonnet call)"
    )
    parser.add_argument("--client-id", required=True, help="Client UUID")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Generate plan but don't save to DB",
    )
    parser.add_argument(
        "--output",
        help="Write markdown to this file path",
    )
    args = parser.parse_args()

    build_plan(args.client_id, dry_run=args.dry_run, output_path=args.output)
