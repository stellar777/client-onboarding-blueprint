"""Pipeline orchestrator — runs 12 steps in dependency order.

Usage:
    python3 pipeline/orchestrate.py --client-id <uuid>
    python3 pipeline/orchestrate.py --client-id <uuid> --dry-run
    python3 pipeline/orchestrate.py --client-id <uuid> --auto
    python3 pipeline/orchestrate.py --client-id <uuid> --step 04_scrutinize
    python3 pipeline/orchestrate.py --client-id test --dry-run --from-json examples/sample_client_context.json

Design: each step lives in its own file under steps/ and exposes a single
`step(client_id, ctx, dry_run, auto) -> bool` function. Add, remove, or
reorder steps by editing STEP_FNS, ALL_STEPS, and PARALLEL_RESEARCH below.
"""

import argparse
import json
import os
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pipeline._helpers import (
    load_client_context,
    update_onboarding_status,
    PROJECT_ROOT,
)
from pipeline.steps import (
    step_01_repo, step_02_intelligence, step_03_transcript, step_04_scrutinize,
    step_05_icp, step_06_copy_research, step_07_offers, step_08_campaign_plan,
    step_09_kickoff_email, step_10_crm_tasks, step_11_crm_docs, step_12_status,
)

# Notifications module is split into its own package (ported in a later task).
from notifications.discord import notify as _discord_notify
from notifications.discord import pipeline_summary as _discord_pipeline_summary


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

ALL_STEPS = [
    "01_repo",
    "02_intelligence",
    "03_transcript",
    "04_scrutinize",
    "05_icp",
    "06_copy_research",
    "07_offers",
    "08_campaign_plan",
    "09_kickoff_email",
    "10_crm_tasks",
    "11_crm_docs",
    "12_status",
]

STEP_FNS = {
    "01_repo": step_01_repo.step,
    "02_intelligence": step_02_intelligence.step,
    "03_transcript": step_03_transcript.step,
    "04_scrutinize": step_04_scrutinize.step,
    "05_icp": step_05_icp.step,
    "06_copy_research": step_06_copy_research.step,
    "07_offers": step_07_offers.step,
    "08_campaign_plan": step_08_campaign_plan.step,
    "09_kickoff_email": step_09_kickoff_email.step,
    "10_crm_tasks": step_10_crm_tasks.step,
    "11_crm_docs": step_11_crm_docs.step,
    "12_status": step_12_status.step,
}

# Scrutinize runs first (highest value, needs API connection before contention).
# Then remaining research runs in parallel with max 3 workers to avoid Errno 35.
SEQUENTIAL_FIRST = ["04_scrutinize"]
PARALLEL_RESEARCH = ["02_intelligence", "03_transcript", "05_icp", "06_copy_research"]
PARALLEL_MAX_WORKERS = 3


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _ask(prompt: str) -> str:
    try:
        return input(f"\n  >> {prompt}: ").strip()
    except (EOFError, KeyboardInterrupt):
        print("\n  Cancelled.")
        sys.exit(0)


def _run_subprocess(cmd: list[str], label: str) -> bool:
    print(f"  $ {' '.join(cmd[:6])}{'...' if len(cmd) > 6 else ''}")
    result = subprocess.run(cmd, capture_output=True, text=True, cwd=str(PROJECT_ROOT), timeout=600)
    if result.stdout:
        lines = result.stdout.strip().splitlines()
        if len(lines) > 30:
            print(f"  ({len(lines) - 30} lines omitted)")
        for line in lines[-30:]:
            print(f"  {line}")
    if result.returncode != 0:
        print(f"  ERROR [{label}]: {result.stderr[:500]}")
        return False
    return True


def _check_script(rel_path: str) -> bool:
    if not (PROJECT_ROOT / rel_path).exists():
        print(f"  WARNING: {rel_path} not found. Skipping.")
        return False
    return True


def _slugify(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


# ---------------------------------------------------------------------------
# Pipeline runner
# ---------------------------------------------------------------------------

def run_pipeline(
    client_id: str,
    step: str | None = None,
    dry_run: bool = False,
    auto: bool = False,
    from_json: str | None = None,
):
    print(f"\n{'='*60}")
    print(f"  CLIENT ONBOARDING PIPELINE")
    print(f"{'='*60}")
    print(f"  Client:   {client_id}")
    print(f"  Mode:     {'step: ' + step if step else 'full pipeline'}")
    print(f"  Dry run:  {dry_run}")
    print(f"  Auto:     {auto}")
    print(f"{'='*60}\n")

    if from_json:
        ctx = json.loads(Path(from_json).read_text(encoding="utf-8"))
    else:
        ctx = load_client_context(client_id)
    if not ctx.get("onboarding"):
        print(f"ERROR: No onboarding record for client {client_id}")
        sys.exit(1)

    company = ctx["company_name"]
    print(f"  Company: {company}\n")

    # ----- Single step mode -----
    if step:
        if step not in STEP_FNS:
            print(f"  Unknown step: {step}")
            print(f"  Available: {', '.join(ALL_STEPS)}")
            sys.exit(1)
        print(f"  [Running: {step}]")
        ok = STEP_FNS[step](client_id, ctx, dry_run, auto)
        print(f"\n  [{step}] {'done' if ok else 'paused/failed'}.")
        return

    # ----- Full pipeline -----

    _discord_notify(f"Starting onboarding pipeline for **{company}**", "Pipeline Started")
    pipeline_errors: list[tuple[str, str]] = []

    # Step 01: Create client repo
    _header("STEP 01: Create Client Repo")
    if not STEP_FNS["01_repo"](client_id, ctx, dry_run, auto):
        pipeline_errors.append(("Repo", "Failed to create/push"))

    # Status: researching
    if not dry_run and not from_json:
        try:
            update_onboarding_status(client_id, "researching")
        except Exception:
            pass

    # Step 04: Scrutinize runs first (avoids parallel API contention)
    _header("STEP 04: Scrutinize OB Form")
    if not STEP_FNS["04_scrutinize"](client_id, ctx, dry_run, auto):
        pipeline_errors.append(("Scrutinize", "Failed or paused"))

    # Steps 02,03,05,06: Remaining research (parallel in auto, sequential otherwise)
    _header("STEPS 02,03,05,06: Research Phase")

    if auto:
        research_failures = _run_parallel(client_id, ctx, dry_run)
        pipeline_errors.extend(research_failures)
    else:
        for s in PARALLEL_RESEARCH:
            print(f"\n  [{s}]")
            if not STEP_FNS[s](client_id, ctx, dry_run, auto):
                pipeline_errors.append((s, "Failed or paused"))

    # Reload context — research steps wrote new data
    if not from_json:
        ctx = load_client_context(client_id)

    # Step 07: Offers
    _header("STEP 07: Generate & Score Offers")
    if not STEP_FNS["07_offers"](client_id, ctx, dry_run, auto):
        pipeline_errors.append(("Offers", "Failed to generate"))
    if not dry_run and not from_json:
        try:
            update_onboarding_status(client_id, "offers_generated")
        except Exception:
            pass

    # Step 08: Campaign plan
    _header("STEP 08: Campaign Plan")
    if not STEP_FNS["08_campaign_plan"](client_id, ctx, dry_run, auto):
        print("\n  Pipeline paused at 08_campaign_plan.")
        return
    if not dry_run and not from_json:
        try:
            update_onboarding_status(client_id, "plan_built")
        except Exception:
            pass

    # Step 09: Kickoff email
    _header("STEP 09: Kickoff Email")
    STEP_FNS["09_kickoff_email"](client_id, ctx, dry_run, auto)

    # Steps 10-12: CRM tasks + Docs + Status
    _header("STEPS 10-12: CRM & Status Update")
    STEP_FNS["10_crm_tasks"](client_id, ctx, dry_run, auto)

    # Reload context to pick up all generated data for docs
    if not from_json:
        ctx = load_client_context(client_id)
    STEP_FNS["11_crm_docs"](client_id, ctx, dry_run, auto)
    STEP_FNS["12_status"](client_id, ctx, dry_run, auto)

    # Reload for final summary
    if not from_json:
        ctx = load_client_context(client_id)

    # Send rich Discord summary
    _discord_pipeline_summary(ctx, client_id, pipeline_errors if pipeline_errors else None)

    # Done
    print(f"\n{'='*60}")
    print(f"  PIPELINE COMPLETE: {company}")
    print(f"  Status: ready")
    print(f"{'='*60}")
    print(f"\n  Deliverables:")
    print(f"    - Campaign plan: .tmp/campaign_plans/")
    print(f"    - Kickoff email: .tmp/kickoff_emails/")
    print(f"    - Offers in DB: client_offers table")
    print(f"    - CRM tasks + docs created")
    print(f"    - GitHub repo created")
    print(f"    - Discord summary sent")
    print(f"\n  Next: Review deliverables, send kickoff email, begin infrastructure setup.")


def _run_parallel(client_id: str, ctx: dict, dry_run: bool) -> list[tuple[str, str]]:
    """Run research steps in parallel (auto mode). Returns list of (step, error) tuples."""
    results = {}
    errors: list[tuple[str, str]] = []
    with ThreadPoolExecutor(max_workers=PARALLEL_MAX_WORKERS) as pool:
        futures = {
            pool.submit(STEP_FNS[s], client_id, ctx, dry_run, True): s
            for s in PARALLEL_RESEARCH
        }
        for future in as_completed(futures):
            name = futures[future]
            try:
                results[name] = future.result()
                if not results[name]:
                    errors.append((name, "Step returned failure"))
                print(f"  [{name}] {'OK' if results[name] else 'FAILED'}")
            except Exception as e:
                print(f"  [{name}] ERROR: {e}")
                results[name] = False
                errors.append((name, str(e)[:100]))

    if errors:
        print(f"\n  Warning: {', '.join(e[0] for e in errors)} had issues. Continuing with available data.")
    return errors


def _run_parallel_final(client_id: str, ctx: dict, dry_run: bool):
    """Run CRM + status update in parallel."""
    with ThreadPoolExecutor(max_workers=2) as pool:
        f1 = pool.submit(STEP_FNS["10_crm_tasks"], client_id, ctx, dry_run, True)
        f2 = pool.submit(STEP_FNS["12_status"], client_id, ctx, dry_run, True)
        for f in as_completed([f1, f2]):
            try:
                f.result()
            except Exception as e:
                print(f"  ERROR: {e}")


def _header(text: str):
    print(f"\n{'─'*50}")
    print(f"  {text}")
    print(f"{'─'*50}")


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Master orchestrator for client onboarding",
        epilog=f"Steps: {', '.join(ALL_STEPS)}",
    )
    parser.add_argument("--client-id", required=True, help="Client UUID from the DB")
    parser.add_argument("--step", help="Run a single step instead of full pipeline")
    parser.add_argument("--dry-run", action="store_true", help="No writes to DB or external systems")
    parser.add_argument("--auto", action="store_true", help="Skip user checkpoints, run parallel where safe")
    parser.add_argument("--from-json", help="Load client context from a JSON file instead of DB. For dry-run testing.")
    args = parser.parse_args()

    run_pipeline(
        args.client_id,
        step=args.step,
        dry_run=args.dry_run,
        auto=args.auto,
        from_json=args.from_json,
    )
