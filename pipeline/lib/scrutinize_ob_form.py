"""Scrutinize a client's onboarding form data with 5 focused LLM calls.

Finds gaps, contradictions, red flags, strategic angles, and generates
follow-up questions. Results are saved to the DB (scrutiny_data field).

Usage:
    python3 pipeline/lib/scrutinize_ob_form.py --client-id <uuid>
    python3 pipeline/lib/scrutinize_ob_form.py --client-id <uuid> --dry-run

Cost: ~$0.25 (5 Sonnet calls)
"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from pipeline._helpers import (
    load_client_context,
    call_sonnet,
    call_sonnet_json,
    update_onboarding_field,
)
from pipeline._prompt_loader import load_prompt, render


PROMPT_FILE = "scrutinize.prompt.md"


def _intelligence_block(intelligence: dict | None, header: str = "INTELLIGENCE DATA (background research on this company)") -> str:
    if not intelligence:
        return ""
    return f"\n{header}:\n{json.dumps(intelligence, indent=2)}\n"


# ---------------------------------------------------------------------------
# 1. Completeness check
# ---------------------------------------------------------------------------

def check_completeness(form_data: dict, intelligence: dict | None = None) -> dict:
    prompt = load_prompt(PROMPT_FILE, label="completeness")
    user = render(
        prompt["user"],
        form_data=json.dumps(form_data, indent=2),
        intelligence_block=_intelligence_block(intelligence),
    )
    return call_sonnet_json(prompt["system"], user)


# ---------------------------------------------------------------------------
# 2. Consistency check
# ---------------------------------------------------------------------------

def check_consistency(form_data: dict, intelligence: dict | None = None) -> dict:
    prompt = load_prompt(PROMPT_FILE, label="consistency")
    user = render(
        prompt["user"],
        form_data=json.dumps(form_data, indent=2),
        intelligence_block=_intelligence_block(intelligence),
    )
    return call_sonnet_json(prompt["system"], user)


# ---------------------------------------------------------------------------
# 3. Red flags
# ---------------------------------------------------------------------------

def check_red_flags(form_data: dict, intelligence: dict | None = None) -> dict:
    prompt = load_prompt(PROMPT_FILE, label="red_flags")
    user = render(
        prompt["user"],
        form_data=json.dumps(form_data, indent=2),
        intelligence_block=_intelligence_block(intelligence),
    )
    return call_sonnet_json(prompt["system"], user)


# ---------------------------------------------------------------------------
# 4. Strategic assessment
# ---------------------------------------------------------------------------

def strategic_assessment(form_data: dict, intelligence: dict | None = None) -> dict:
    prompt = load_prompt(PROMPT_FILE, label="strategy")
    user = render(
        prompt["user"],
        form_data=json.dumps(form_data, indent=2),
        intelligence_block=_intelligence_block(intelligence),
    )
    return call_sonnet_json(prompt["system"], user)


# ---------------------------------------------------------------------------
# 5. Follow-up questions
# ---------------------------------------------------------------------------

def generate_followup_questions(
    form_data: dict,
    completeness: dict,
    consistency: dict,
    red_flags: dict,
    strategy: dict,
    intelligence: dict | None = None,
) -> str:
    prompt = load_prompt(PROMPT_FILE, label="followup_questions")
    user = render(
        prompt["user"],
        form_data=json.dumps(form_data, indent=2),
        completeness=json.dumps(completeness, indent=2),
        consistency=json.dumps(consistency, indent=2),
        red_flags=json.dumps(red_flags, indent=2),
        strategy=json.dumps(strategy, indent=2),
        intelligence_block=_intelligence_block(intelligence, header="INTELLIGENCE DATA"),
    )
    return call_sonnet(prompt["system"], user, max_tokens=3000)


# ---------------------------------------------------------------------------
# Main orchestrator
# ---------------------------------------------------------------------------

def scrutinize(client_id: str, dry_run: bool = False) -> dict:
    ctx = load_client_context(client_id)
    ob = ctx.get("onboarding")
    if not ob:
        print(f"ERROR: No onboarding record found for client {client_id}")
        sys.exit(1)

    form_data = ob.get("form_data") or ob
    intelligence = ctx.get("intelligence")
    company = ctx.get("company_name", "Unknown")

    print(f"Scrutinizing onboarding form for: {company}")
    if dry_run:
        print("(dry run -- results will NOT be saved to DB)\n")
    else:
        print()

    print("[1/5] Checking completeness...")
    completeness = check_completeness(form_data, intelligence)

    print("[2/5] Checking consistency...")
    consistency = check_consistency(form_data, intelligence)

    print("[3/5] Checking red flags...")
    red_flags = check_red_flags(form_data, intelligence)

    print("[4/5] Running strategic assessment...")
    strategy = strategic_assessment(form_data, intelligence)

    print("[5/5] Generating follow-up questions...")
    followup = generate_followup_questions(
        form_data, completeness, consistency, red_flags, strategy, intelligence
    )

    print("Done.\n")

    results = {
        "completeness": completeness,
        "consistency": consistency,
        "red_flags": red_flags,
        "strategy": strategy,
        "followup_questions": followup,
    }

    if not dry_run:
        structured = {
            "completeness": completeness,
            "consistency": consistency,
            "red_flags": red_flags,
            "strategy": strategy,
        }
        update_onboarding_field(client_id, "scrutiny_data", structured)
        print("Saved scrutiny_data to DB.")

    return results


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Scrutinize a client's onboarding form (5 LLM calls)"
    )
    parser.add_argument("--client-id", required=True, help="Client UUID")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Run analysis but don't save to DB",
    )
    args = parser.parse_args()

    results = scrutinize(args.client_id, dry_run=args.dry_run)
    print(results["followup_questions"])
