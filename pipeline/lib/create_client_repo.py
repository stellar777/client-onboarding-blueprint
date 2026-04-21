"""Create a client-specific GitHub repo from a template.

Usage:
    python3 pipeline/lib/create_client_repo.py --client-id <uuid> [--dry-run] [--parent-dir <path>]

Clones the configured template repo, customizes it with client data from the DB,
and pushes as a new private repo under the configured GitHub org.

Environment variables (all required unless noted):
    TEMPLATE_REPO_OWNER      GitHub org/user that owns the template and new repos
    CLIENT_REPO_TEMPLATE     Name of the template repo (e.g. 'client-template-v2')
    CLIENT_REPO_PREFIX       Optional. Prefix for new client repo names (default 'client-')
    GITHUB_TOKEN             Required by `gh` CLI for repo creation and push
"""

import os
import re
import json
import shutil
import subprocess
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from pipeline._helpers import (
    load_client_context,
    get_supabase,
    call_sonnet,
    form_val,
    PROJECT_ROOT,
)


def _template_config():
    """Resolve template repo/org config from environment."""
    owner = os.environ.get("TEMPLATE_REPO_OWNER", "")
    template = os.environ.get("CLIENT_REPO_TEMPLATE", "")
    prefix = os.environ.get("CLIENT_REPO_PREFIX", "client-")
    if not owner or not template:
        raise RuntimeError(
            "TEMPLATE_REPO_OWNER and CLIENT_REPO_TEMPLATE must be set in env. "
            "Set SKIP_REPO_STEP=true to skip step 01 entirely."
        )
    template_url = f"https://github.com/{owner}/{template}.git"
    template_local = PROJECT_ROOT / template
    return owner, template, prefix, template_url, template_local


def slugify(name: str) -> str:
    return re.sub(r'[^a-z0-9]+', '-', name.lower()).strip('-')


def run(cmd, cwd=None, check=True, capture=False):
    """Run a subprocess command, print it, and return the result."""
    print(f"  $ {' '.join(cmd)}")
    return subprocess.run(
        cmd,
        cwd=str(cwd) if cwd else None,
        check=check,
        capture_output=capture,
        text=True,
    )


def create_repo(client_id: str, dry_run: bool = False, parent_dir: Path | None = None) -> str:
    """Create a client repo from template. Returns the repo URL."""

    github_org, _template_name, repo_prefix, template_url, template_local = _template_config()

    if parent_dir is None:
        parent_dir = Path(PROJECT_ROOT.parent)

    # --- 1. Load client data ------------------------------------------------
    print("[1/10] Loading client data...")
    ctx = load_client_context(client_id)
    client = ctx["client"]
    ob = ctx.get("onboarding") or {}
    form_data = ctx.get("form_data") or {}
    intelligence = ctx.get("intelligence")
    scrutiny = ctx.get("scrutiny")
    offers = ctx.get("offers") or []
    company_name = ctx["company_name"]

    if not company_name or company_name == "Unknown":
        print("ERROR: No company name found for this client.")
        sys.exit(1)

    domain = client.get("domain") or ob.get("website_url") or form_val(form_data, "website") or ""
    target_industries = ob.get("target_industries") or form_val(form_data, "industr")
    target_titles = ob.get("target_titles") or form_val(form_data, "title")
    tone = ob.get("preferred_tone") or form_val(form_data, "tone")
    reply_handling = ob.get("reply_handling") or form_val(form_data, "reply")
    contact_name = ob.get("contact_name") or form_val(form_data, "contact name")
    contact_email = ob.get("contact_email") or form_val(form_data, "contact email")

    print(f"  Client: {company_name} ({domain})")
    print(f"  Contact: {contact_name} <{contact_email}>")

    # --- 2. Slugify ---------------------------------------------------------
    print("[2/10] Generating repo name...")
    slug = slugify(company_name)
    repo_name = f"{repo_prefix}{slug}"
    target_dir = parent_dir / repo_name
    print(f"  Repo: {github_org}/{repo_name}")
    print(f"  Local: {target_dir}")

    # --- 3. Check if repo exists -------------------------------------------
    print("[3/10] Checking if repo already exists...")
    result = run(
        ["gh", "repo", "view", f"{github_org}/{repo_name}"],
        capture=True, check=False,
    )
    if result.returncode == 0:
        print(f"  WARNING: {github_org}/{repo_name} already exists on GitHub.")
        if not dry_run:
            answer = input("  Continue anyway? (y/N): ").strip().lower()
            if answer != "y":
                print("Aborted.")
                sys.exit(0)
        else:
            print("  (dry-run) Would prompt to continue or abort.")

    if target_dir.exists():
        print(f"  WARNING: Local directory {target_dir} already exists.")
        if not dry_run:
            answer = input("  Delete and re-clone? (y/N): ").strip().lower()
            if answer != "y":
                print("Aborted.")
                sys.exit(0)
            shutil.rmtree(target_dir)
        else:
            print("  (dry-run) Would prompt to delete and re-clone.")

    # --- 4. Clone template --------------------------------------------------
    print("[4/10] Cloning template repo...")
    if dry_run:
        source = template_local if template_local.exists() else template_url
        print(f"  (dry-run) Would clone {source} -> {target_dir}")
    elif template_local.exists():
        print(f"  Using local template: {template_local}")
        shutil.copytree(template_local, target_dir)
    else:
        run(["git", "clone", template_url, str(target_dir)])

    # --- 5. Reset git history ----------------------------------------------
    print("[5/10] Resetting git history...")
    if dry_run:
        print("  (dry-run) Would remove .git and re-init.")
    else:
        git_dir = target_dir / ".git"
        if git_dir.exists():
            shutil.rmtree(git_dir)
        run(["git", "init"], cwd=target_dir)

    # --- 6. Replace all {{placeholders}} in template files -----------------
    print("[6/10] Customizing template files...")
    icp_summary = _icp_summary(form_data)
    from datetime import date
    replacements = {
        "{{CLIENT_NAME}}": company_name,
        "{{CLIENT_ID}}": client_id,
        "{{CLIENT_SLUG}}": slug,
        "{{SUPABASE_CLIENT_ID}}": client_id,
        "{{ICP_SUMMARY}}": icp_summary,
        "{{ONBOARD_DATE}}": date.today().isoformat(),
    }

    if dry_run:
        print("  (dry-run) Would replace placeholders in template files")
        for k, v in list(replacements.items())[:3]:
            print(f"    {k} -> {str(v)[:50]}")
        print("    ...")
    else:
        # Walk the tree and apply {{placeholder}} replacements to text files.
        # The template is adopter-provided; we don't assume specific filenames.
        text_extensions = {".md", ".txt", ".json", ".yml", ".yaml", ".env", ".example"}
        for path in target_dir.rglob("*"):
            if not path.is_file():
                continue
            if path.suffix.lower() not in text_extensions and path.name not in {".env", ".env.example"}:
                continue
            if ".git" in path.parts:
                continue
            try:
                content = path.read_text(encoding="utf-8")
            except (UnicodeDecodeError, PermissionError):
                continue
            new_content = content
            for k, v in replacements.items():
                new_content = new_content.replace(k, str(v))
            if new_content != content:
                path.write_text(new_content, encoding="utf-8")

        # Write a structured CLIENT.json if the template has one or doesn't
        client_json_path = target_dir / "CLIENT.json"
        client_json_path.write_text(json.dumps({
            "client_name": company_name,
            "client_id": client_id,
            "client_slug": slug,
            "supabase_client_id": client_id,
            "icp_summary": icp_summary,
            "target_industries": [i.strip() for i in target_industries.split(",")[:6]] if target_industries else [],
            "target_titles": [t.strip() for t in target_titles.split(",")[:6]] if target_titles else [],
            "scheduling_link": form_val(form_data, "schedul") or form_val(form_data, "calendly") or "",
            "preferred_tone": tone or "professional",
            "reply_handling": reply_handling or "TBD",
            "onboarded_date": date.today().isoformat(),
            "status": "onboarding",
        }, indent=2), encoding="utf-8")

    # --- 7. (Reserved slot — per-template customization hook) --------------
    print("[7/10] (No template-specific customization hook configured.)")

    # --- 8. Populate knowledge/ and client_context/ ------------------------
    print("[8/10] Populating knowledge/ and client_context/...")
    if dry_run:
        files_to_create = [
            "knowledge/client_brief.md",
            "knowledge/intelligence.json",
            "knowledge/followup_questions.md",
            "client_context/company_info/ob_form_raw.json",
            "campaigns/offers.json",
            "campaigns/campaign_plan.md",
        ]
        print("  (dry-run) Would create:")
        for f in files_to_create:
            print(f"    {f}")
    else:
        # knowledge/client_brief.md — use Sonnet to summarize form data
        knowledge_dir = target_dir / "knowledge"
        knowledge_dir.mkdir(parents=True, exist_ok=True)

        if form_data:
            print("  Generating client brief with Sonnet...")
            brief = call_sonnet(
                system="You write concise, structured client briefs for a B2B lead generation agency. "
                       "Output clean markdown. No preamble, no sign-off. Just the brief.",
                user=f"Summarize this onboarding form data into a readable client brief for internal use.\n\n"
                     f"Company: {company_name}\n"
                     f"Domain: {domain}\n\n"
                     f"Form data:\n{json.dumps(form_data, indent=2)}",
                max_tokens=2048,
            )
            (knowledge_dir / "client_brief.md").write_text(brief)
        else:
            (knowledge_dir / "client_brief.md").write_text(
                f"# Client Brief — {company_name}\n\nNo onboarding form data available yet.\n"
            )

        # knowledge/intelligence.json
        if intelligence:
            (knowledge_dir / "intelligence.json").write_text(
                json.dumps(intelligence, indent=2)
            )

        # knowledge/followup_questions.md
        if scrutiny and isinstance(scrutiny, dict):
            questions = scrutiny.get("followup_questions") or scrutiny.get("questions") or []
            if questions:
                lines = [f"# Follow-up Questions — {company_name}\n"]
                for i, q in enumerate(questions if isinstance(questions, list) else [questions], 1):
                    lines.append(f"{i}. {q}")
                (knowledge_dir / "followup_questions.md").write_text("\n".join(lines) + "\n")

        # client_context/company_info/ob_form_raw.json
        ctx_dir = target_dir / "client_context" / "company_info"
        ctx_dir.mkdir(parents=True, exist_ok=True)
        (ctx_dir / "ob_form_raw.json").write_text(
            json.dumps(form_data, indent=2) if form_data else "{}"
        )

        # campaigns/
        campaigns_dir = target_dir / "campaigns"
        campaigns_dir.mkdir(parents=True, exist_ok=True)

        if offers:
            (campaigns_dir / "offers.json").write_text(json.dumps(offers, indent=2))

        # campaign_plan from onboarding data
        campaign_plan = ob.get("campaign_plan")
        if campaign_plan:
            if isinstance(campaign_plan, str):
                (campaigns_dir / "campaign_plan.md").write_text(campaign_plan)
            else:
                (campaigns_dir / "campaign_plan.md").write_text(
                    json.dumps(campaign_plan, indent=2)
                )

    # --- 9. Create GitHub repo and push ------------------------------------
    print("[9/10] Creating GitHub repo and pushing...")
    repo_url = f"https://github.com/{github_org}/{repo_name}"
    if dry_run:
        print(f"  (dry-run) Would create private repo: {repo_url}")
        print(f"  (dry-run) Would commit and push initial setup.")
    else:
        run(["git", "add", "-A"], cwd=target_dir)
        run(["git", "commit", "-m", f"Initial setup for {company_name}"], cwd=target_dir)

        # Try gh repo create — retry once on rate limit
        import time
        for attempt in range(2):
            gh_result = subprocess.run(
                ["gh", "repo", "create", f"{github_org}/{repo_name}",
                 "--private", "--source=.", "--remote=origin", "--push"],
                cwd=str(target_dir), capture_output=True, text=True,
            )
            if gh_result.returncode == 0:
                print(f"  Pushed to GitHub: {repo_url}")
                break
            elif "rate limit" in gh_result.stderr.lower() and attempt == 0:
                print("  GitHub rate limit hit. Waiting 60s and retrying...")
                time.sleep(60)
            elif "already exists" in gh_result.stderr.lower():
                # Repo exists — just add remote and push
                print(f"  Repo already exists. Adding remote and pushing...")
                subprocess.run(["git", "remote", "add", "origin",
                               f"git@github.com:{github_org}/{repo_name}.git"],
                              cwd=str(target_dir), capture_output=True)
                subprocess.run(["git", "push", "-u", "origin", "main"],
                              cwd=str(target_dir), capture_output=True)
                break
            else:
                print(f"  WARNING: GitHub push failed: {gh_result.stderr[:200]}")
                print(f"  Local repo is at {target_dir}. Push manually with:")
                print(f"    cd {target_dir} && gh repo create {github_org}/{repo_name} --private --source=. --push")
                break

    # --- 10. Store repo URL + seed config in DB ----------------------------
    print("[10/10] Storing repo URL in DB...")
    if dry_run:
        print(f"  (dry-run) Would update clients.notes = '{repo_url}' for {client_id}")
        print(f"  (dry-run) Would seed clients.config + slug for {client_id} (only if config is currently empty)")
    else:
        try:
            sb = get_supabase()
            sb.table("clients").update({"notes": repo_url}).eq("id", client_id).execute()
            print(f"  Stored repo URL in clients.notes")
        except Exception as e:
            print(f"  WARNING: Could not store repo URL in DB: {e}")
            print(f"  (The 'notes' column may not exist yet. Repo was still created.)")

        # Seed a starter clients.config from the onboarding form data.
        # Only seed if the config is currently empty ('{}') — never overwrite an
        # existing client's config.
        try:
            sb = get_supabase()
            existing = (
                sb.table("clients")
                .select("config")
                .eq("id", client_id)
                .limit(1)
                .execute()
            )
            current_config = (existing.data[0].get("config") if existing.data else None) or {}
            if current_config == {}:
                niches = (
                    [n.strip() for n in target_industries.split(",") if n.strip()]
                    if target_industries
                    else []
                )
                # Minimal, generic starter config. Adopters tune their own keys.
                config = {
                    "niches": niches,
                    "signal_weights": {"default": 5},
                    "signal_tiers": {"red_hot": 150, "hot": 100, "warm": 50, "cool": 20, "cold": 0},
                    "recency_multipliers": {"1d": 1.5, "7d": 1.2, "14d": 1.0, "30d": 0.7, "older": 0.3},
                }
                sb.table("clients").update({"config": config, "slug": slug}).eq("id", client_id).execute()
                print(f"  Seeded clients.config + slug='{slug}' (was empty)")
            else:
                print(f"  Skipped clients.config seed (already populated for this client)")
        except Exception as e:
            print(f"  WARNING: Could not seed clients.config: {e}")

    print(f"\nDone! Repo: {repo_url}")
    if not dry_run:
        print(f"Local path: {target_dir}")
    return repo_url


def _icp_summary(form_data) -> str:
    """Build a one-liner ICP summary from form data (dict or list of {label,value})."""
    parts = []
    for fragment in ["industr", "title", "company size", "geography", "location"]:
        val = form_val(form_data, fragment)
        if val:
            parts.append(str(val))
    return "; ".join(parts) if parts else "Not specified"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Create a client repo from template.")
    parser.add_argument("--client-id", required=True, help="Client UUID")
    parser.add_argument("--dry-run", action="store_true", help="Print what would happen without executing")
    parser.add_argument("--parent-dir", type=Path, default=None, help="Directory to clone into (default: one level above repo root)")
    args = parser.parse_args()

    create_repo(args.client_id, dry_run=args.dry_run, parent_dir=args.parent_dir)
