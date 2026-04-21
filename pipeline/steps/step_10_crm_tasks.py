"""Step 10 — Create CRM (ClickUp) tasks for service delivery.

Reads: ctx.company_name, env CRM_ASSIGNEES, CRM_PARENT_FOLDER_ID
Writes: creates tasks in the client's CRM list (or creates a new list)
Cost: none (CRM API)
Skip-condition: CRM not configured (module import fails)
"""
from __future__ import annotations

import os
import sys
import json
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from pipeline._helpers import PROJECT_ROOT, load_env


# Assignee user IDs — configure via env CRM_ASSIGNEES="id1,id2,id3"
CRM_ASSIGNEES = [int(x) for x in os.environ.get("CRM_ASSIGNEES", "").split(",") if x.strip()]


# Task list is loaded from config/tasks.json (user-editable) or tasks.example.json (shipped default).
TASKS_CONFIG = PROJECT_ROOT / "config" / "tasks.json"
TASKS_EXAMPLE = PROJECT_ROOT / "config" / "tasks.example.json"


def _load_tasks() -> list[tuple[str, str, str]]:
    path = TASKS_CONFIG if TASKS_CONFIG.exists() else TASKS_EXAMPLE
    data = json.loads(path.read_text(encoding="utf-8"))
    return [(t["name"], t["priority"], t.get("description", "")) for t in data["tasks"]]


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
    company = ctx["company_name"]

    # Task list comes from config/tasks.json (user-editable) or config/tasks.example.json.
    tasks = _load_tasks()

    if not auto:
        resp = _ask(f"Creating {len(tasks)} CRM tasks for {company}. Confirm? (y/n)")
        if resp.lower() == "n":
            return False

    if dry_run:
        print(f"  [DRY RUN] Would create {len(tasks)} CRM tasks:")
        for name, pri, _desc in tasks:
            print(f"    [{pri}] {name}")
        return True

    try:
        sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
        from crm.clickup_client import ClickUpClient

        client = ClickUpClient()

        # Find the client's list — check list names AND folder names
        hierarchy = client.get_full_hierarchy()
        target_list_id = None
        company_lower = company.lower()

        for space in hierarchy.get("spaces", []):
            for folder in space.get("folders", []):
                for lst in folder.get("lists", []):
                    name_lower = lst["name"].lower()
                    if (company_lower in name_lower
                            or company_lower.split()[0] in name_lower):
                        target_list_id = lst["id"]
                        print(f"  Found list: {lst['name']} in {folder['name']} ({lst['id']})")
                        break
                if target_list_id:
                    break
            if target_list_id:
                break

        if not target_list_id:
            # Fall back: create a new list in the configured parent folder
            parent_folder_id = os.environ.get("CRM_PARENT_FOLDER_ID", "")
            if not parent_folder_id:
                print("  ERROR: No matching list found and CRM_PARENT_FOLDER_ID not set.")
                return False
            print("  No matching list found. Creating one in parent folder...")
            try:
                new_list = client._request(
                    "POST", f"/folder/{parent_folder_id}/list",
                    body={
                        "name": company.upper(),
                        "status": {"color": __import__("random").choice(
                            ["#2563eb", "#059669", "#d97706", "#dc2626", "#7c3aed", "#0891b2"]
                        )},
                    },
                )
                target_list_id = new_list["id"]
                print(f"  Created list: {new_list['name']} ({target_list_id})")
            except Exception as e:
                print(f"  ERROR creating list: {e}")
                return False

        # Check existing tasks to avoid duplicates
        existing = client.get_all_tasks(target_list_id)
        existing_names = {t["name"].lower() for t in existing}

        created = 0
        skipped = 0
        for name, priority, description in tasks:
            full_name = f"[{company}] {name}"
            if full_name.lower() in existing_names:
                skipped += 1
                continue
            try:
                client.create_task(
                    target_list_id,
                    full_name,
                    description=description,
                    priority={"urgent": 1, "high": 2, "normal": 3, "low": 4}.get(priority, 3),
                    assignees=CRM_ASSIGNEES,
                )
                created += 1
            except Exception as e:
                print(f"  Failed to create '{name}': {e}")

        print(f"  Created {created}/{len(tasks)} tasks, skipped {skipped} duplicates.")
        _discord_notify(f"Created {created} CRM tasks", f"CRM — {company}")
        return True

    except ImportError:
        print("  WARNING: CRM client not available. Skipping.")
        return True
    except Exception as e:
        print(f"  ERROR creating CRM tasks: {e}")
        return False
