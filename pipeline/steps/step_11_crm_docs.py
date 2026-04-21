"""Step 11 — Create CRM Doc with pipeline deliverables.

Reads: ctx, .tmp/campaign_plans/{slug}_campaign_plan.md,
       .tmp/linkedin_content/{slug}/content_plan.md
Writes: creates a single multi-page doc under the client's CRM list +
        an Onboarding Form doc
Cost: none (CRM API)
Skip-condition: CRM env vars not set (CLICKUP_ACCESS_TOKEN, CLICKUP_TEAM_ID)
"""
from __future__ import annotations

import os
import re
import sys
import json
import urllib.request
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from pipeline._helpers import PROJECT_ROOT, load_env


def _slugify(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def step(client_id: str, ctx: dict, dry_run: bool = False, auto: bool = False) -> bool:
    """Step entrypoint called by orchestrate.py."""
    company = ctx["company_name"]
    slug = _slugify(company)
    # --- Gather page content ---

    # Page 1: Niches + Offers
    page1_content = ""
    offers = ctx.get("offers", [])
    plan_text = ""
    # Pull niches from campaign plan if available
    plan_path = PROJECT_ROOT / ".tmp" / "campaign_plans" / f"{slug}_campaign_plan.md"
    if plan_path.exists():
        plan_text = plan_path.read_text(encoding="utf-8")
        plan_sections = re.split(r'(?=^## \d+\.)', plan_text, flags=re.MULTILINE)
        for s in plan_sections:
            if '1.' in s[:10] and 'niche' in s[:80].lower():
                page1_content += s.strip() + "\n\n"
                break
    if offers:
        page1_content += f"## Ranked Offers\n\n"
        page1_content += "| # | Type | Name | Score | Tier |\n|---|------|------|-------|------|\n"
        for o in offers:
            page1_content += f"| {o.get('rank','-')} | {o.get('type','-')} | {o.get('name','-')} | {o.get('combined_score','-')} | {o.get('tier','-')} |\n"
        page1_content += "\n---\n\n"
        for o in offers[:5]:
            page1_content += f"### #{o.get('rank')} — {o.get('name')}\n\n"
            page1_content += f"**Type:** {o.get('type')}  |  **Tier:** {o.get('tier')}  |  **Score:** {o.get('combined_score')}\n\n"
            if o.get("offer_text"):
                page1_content += f"**Email Copy**\n\n{o['offer_text']}\n\n"
            if o.get("guarantee"):
                page1_content += f"**Guarantee:** {o['guarantee']}\n\n"
            if o.get("bridge_sentence"):
                page1_content += f"**Bridge:** {o['bridge_sentence']}\n\n"
            page1_content += "---\n\n"

    if not page1_content.strip():
        page1_content = f"# Niches + Offers — {company}\n\n(No data available yet.)"

    # Page 2: Email Copy Templates — section 3 of campaign plan
    page2_content = ""
    if plan_path.exists():
        if not plan_text:
            plan_text = plan_path.read_text(encoding="utf-8")
        plan_sections = re.split(r'(?=^## \d+\.)', plan_text, flags=re.MULTILINE)
        for s in plan_sections:
            if '3.' in s[:10] and ('copy' in s[:80].lower() or 'template' in s[:80].lower()):
                page2_content = s.strip()
                break
    if not page2_content:
        page2_content = f"## Email Copy Templates\n\n(Campaign plan section 3 not available.)"

    # Page 3: LinkedIn Content Plan — section 4
    page3_content = ""
    li_path = PROJECT_ROOT / ".tmp" / "linkedin_content" / slug / "content_plan.md"
    if li_path.exists():
        page3_content = li_path.read_text(encoding="utf-8").strip()
    elif plan_path.exists():
        plan_sections = re.split(r'(?=^## \d+\.)', plan_text, flags=re.MULTILINE)
        for s in plan_sections:
            if '4.' in s[:10] and ('linkedin' in s[:80].lower() or 'content' in s[:80].lower()):
                page3_content = s.strip()
                break
    if not page3_content:
        page3_content = "## LinkedIn Content Plan\n\n(Not generated yet.)"

    # Page 4: LinkedIn DM + Signal Routing — section 5
    page4_content = ""
    if plan_path.exists():
        plan_sections = re.split(r'(?=^## \d+\.)', plan_text, flags=re.MULTILINE)
        for s in plan_sections:
            if '5.' in s[:10] and ('dm' in s[:80].lower() or 'signal' in s[:80].lower() or 'linkedin' in s[:80].lower()):
                page4_content = s.strip()
                break
    if not page4_content:
        page4_content = "## LinkedIn DM + Signal Routing\n\n(Not generated yet.)"

    # Build the pages list
    pages_to_create = [
        ("Niches + Offers", page1_content, True),
        ("Email Copy Templates", page2_content, False),
        ("LinkedIn Content Plan", page3_content, False),
        ("LinkedIn DM + Signal Routing", page4_content, False),
    ]

    doc_name = f"[{company}] GTM Strategy"

    if dry_run:
        print(f"  [DRY RUN] Would create CRM Doc: {doc_name}")
        for name, _, _ in pages_to_create:
            print(f"    Page: {name}")
        return True

    try:
        load_env()
        token = os.environ.get("CLICKUP_ACCESS_TOKEN", "")
        team_id = os.environ.get("CLICKUP_TEAM_ID", "")
        if not token or not team_id:
            print("  WARNING: CLICKUP_ACCESS_TOKEN or CLICKUP_TEAM_ID not set.")
            return True

        # Find the client's CRM list ID for doc nesting
        sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
        from crm.clickup_client import ClickUpClient
        cu = ClickUpClient()
        target_list_id = None
        for space in cu.get_full_hierarchy().get("spaces", []):
            for folder in space.get("folders", []):
                for lst in folder.get("lists", []):
                    if company.lower() in lst["name"].lower() or company.lower().split()[0] in lst["name"].lower():
                        target_list_id = lst["id"]
                        break
                if target_list_id:
                    break
            if target_list_id:
                break

        # Check existing docs to avoid duplicates
        req = urllib.request.Request(
            f"https://api.clickup.com/api/v3/workspaces/{team_id}/docs",
            headers={"Authorization": token},
        )
        resp = urllib.request.urlopen(req, timeout=10)
        existing_docs = json.loads(resp.read())
        existing_names = {d["name"].lower() for d in existing_docs if isinstance(existing_docs, list)} if isinstance(existing_docs, list) else {d["name"].lower() for d in existing_docs.get("docs", [])}

        if doc_name.lower() in existing_names:
            print(f"    {doc_name} — already exists, skipping")
            return True

        # Create the single doc
        doc_payload: dict[str, Any] = {"name": doc_name}
        if target_list_id:
            doc_payload["parent"] = {"id": str(target_list_id), "type": 6}
        doc_body = json.dumps(doc_payload).encode()
        req = urllib.request.Request(
            f"https://api.clickup.com/api/v3/workspaces/{team_id}/docs",
            data=doc_body,
            headers={"Authorization": token, "Content-Type": "application/json"},
        )
        resp = urllib.request.urlopen(req, timeout=10)
        doc = json.loads(resp.read())
        doc_id = doc["id"]
        print(f"    Created doc: {doc_name} (id: {doc_id})")

        # Get the auto-created first page
        req = urllib.request.Request(
            f"https://api.clickup.com/api/v3/workspaces/{team_id}/docs/{doc_id}/pages",
            headers={"Authorization": token},
        )
        resp = urllib.request.urlopen(req, timeout=10)
        pages_resp = json.loads(resp.read())
        page_list = pages_resp if isinstance(pages_resp, list) else pages_resp.get("pages", [])

        for page_name, content, is_first in pages_to_create:
            if is_first and page_list:
                # Edit the auto-created first page
                page_id = page_list[0]["id"]
                edit_body = json.dumps({"name": page_name, "content": content}).encode()
                req = urllib.request.Request(
                    f"https://api.clickup.com/api/v3/workspaces/{team_id}/docs/{doc_id}/pages/{page_id}",
                    data=edit_body,
                    method="PUT",
                    headers={"Authorization": token, "Content-Type": "application/json"},
                )
                urllib.request.urlopen(req, timeout=10)
            else:
                # Create additional pages
                page_body = json.dumps({"name": page_name, "content": content}).encode()
                req = urllib.request.Request(
                    f"https://api.clickup.com/api/v3/workspaces/{team_id}/docs/{doc_id}/pages",
                    data=page_body,
                    headers={"Authorization": token, "Content-Type": "application/json"},
                )
                urllib.request.urlopen(req, timeout=10)
            print(f"    Page: {page_name} — {'updated' if is_first else 'created'}")

        print(f"  Doc '{doc_name}' with {len(pages_to_create)} pages created.")

        # Also create Onboarding Form doc
        ob_doc_name = f"[{company}] Onboarding Form"
        if ob_doc_name.lower() not in existing_names:
            fd = ctx.get("form_data") or []
            ob_body = f"# Onboarding Form — {company}\n\n"
            ob_body += f"**Submitted:** {(ctx.get('onboarding') or {}).get('submitted_at', 'N/A')}\n\n---\n\n"
            if isinstance(fd, list):
                for field in fd:
                    label = field.get("label", "")
                    value = field.get("value", "")
                    if not value:
                        continue
                    if isinstance(value, list):
                        value = ", ".join(str(v) for v in value)
                    ob_body += f"### {label}\n\n{value}\n\n"
            elif isinstance(fd, dict):
                for k, v in fd.items():
                    if v:
                        ob_body += f"### {k}\n\n{v}\n\n"

            ob_req = urllib.request.Request(
                f"https://api.clickup.com/api/v3/workspaces/{team_id}/docs",
                data=json.dumps({"name": ob_doc_name, "parent": {"id": str(target_list_id), "type": 6}}).encode(),
                headers={"Authorization": token, "Content-Type": "application/json"},
            )
            ob_doc = json.loads(urllib.request.urlopen(ob_req, timeout=10).read())
            ob_pages = json.loads(urllib.request.urlopen(urllib.request.Request(
                f"https://api.clickup.com/api/v3/workspaces/{team_id}/docs/{ob_doc['id']}/pages",
                headers={"Authorization": token},
            ), timeout=10).read())
            ob_pid = (ob_pages[0] if isinstance(ob_pages, list) else ob_pages.get("pages", [{}])[0])["id"]
            urllib.request.urlopen(urllib.request.Request(
                f"https://api.clickup.com/api/v3/workspaces/{team_id}/docs/{ob_doc['id']}/pages/{ob_pid}",
                data=json.dumps({"name": ob_doc_name, "content": ob_body}).encode(),
                method="PUT",
                headers={"Authorization": token, "Content-Type": "application/json"},
            ), timeout=10)
            print(f"  Onboarding Form doc created.")

        return True
    except Exception as e:
        print(f"  ERROR creating docs: {e}")
        return False
