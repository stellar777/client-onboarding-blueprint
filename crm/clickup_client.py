#!/usr/bin/env python3
"""
ClickUp CRM Adapter (API v2)

Default CRM adapter for the client-onboarding-blueprint. The pipeline step files
(`pipeline/steps/step_10_crm_tasks.py`, `pipeline/steps/step_11_crm_docs.py`)
import `ClickUpClient` from this module to create tasks and attach docs.

----------------------------------------------------------------------------
Environment variables read:
    CLICKUP_ACCESS_TOKEN   — OAuth / personal access token (required)
    CRM_WORKSPACE_ID       — ClickUp team/workspace ID (optional; falls back to
                             first workspace the token can see)
    CRM_PARENT_FOLDER_ID   — Default folder to create new lists under (optional;
                             used by callers that POST to /folder/{id}/list)
    CRM_ASSIGNEES          — Optional JSON map of "name" → ClickUp user ID, e.g.
                             {"alice": 12345, "bob": 67890}. Used by
                             `resolve_assignees()` as a first lookup pass before
                             falling back to the workspace member list.
    CRM_DEFAULT_ASSIGNEE   — Optional name used when a caller passes "me" to
                             `resolve_assignees()`. If unset, "me" is looked up
                             against the workspace member list directly.

----------------------------------------------------------------------------
Public interface (the 6 methods the pipeline depends on):
    ClickUpClient()                                  — no-arg constructor
    .create_task(list_id, name, **fields)            — create a task
    .get_all_tasks(list_id, **filters)               — paginated task list
    .get_full_hierarchy(team_id=None)                — {"spaces":[{"folders":[{"lists":[...]}]}]}
    ._request(method, path, body=None, params=None)  — raw HTTP escape hatch
    .resolve_assignees(names, team_id=None)          — ["name", ...] → [user_id, ...]

Additional helpers (get_task, update_task, search_tasks, upload_attachment,
custom field helpers) are provided for convenience but are not required by the
blueprint pipeline.

----------------------------------------------------------------------------
To swap CRMs:
    Replace this file with an adapter exposing the same class name
    (`ClickUpClient`) and the same method signatures listed above. Example: a
    Notion adapter could use the Notion API to create pages with the same
    interface — `create_task(list_id=database_id, name=title, ...)`,
    `get_full_hierarchy()` returning a workspace → databases shape mapped into
    the spaces/folders/lists keys, etc. The step files do not know or care
    which CRM is behind the adapter, as long as the method signatures hold.

----------------------------------------------------------------------------
CLI:
    python3 crm/clickup_client.py hierarchy
    python3 crm/clickup_client.py workspaces
    python3 crm/clickup_client.py spaces
    python3 crm/clickup_client.py folders --space-id 12345
    python3 crm/clickup_client.py lists --folder-id 67890
    python3 crm/clickup_client.py create --list-id 123 --name "My task" --priority 3
    python3 crm/clickup_client.py tasks --list-id 123
    python3 crm/clickup_client.py search --statuses "Open" --tags "outbound"

Dependencies: Python 3 stdlib only (no `requests`, no `httpx`).
"""

import os
import sys
import json
import time
import argparse
import logging
import urllib.request
import urllib.parse
import urllib.error
from pathlib import Path
from datetime import datetime
from typing import Optional, List, Dict, Any

# ---------------------------------------------------------------------------
# Optional .env loader
# ---------------------------------------------------------------------------
try:
    from dotenv import load_dotenv  # type: ignore
    # Load from CWD and from blueprint root if present.
    load_dotenv()
    _blueprint_root = Path(__file__).resolve().parent.parent
    env_file = _blueprint_root / ".env"
    if env_file.exists():
        load_dotenv(env_file)
except ImportError:
    # Fallback manual .env loader — search CWD and blueprint root.
    for _candidate in (Path.cwd() / ".env", Path(__file__).resolve().parent.parent / ".env"):
        if _candidate.exists():
            try:
                with open(_candidate) as _f:
                    for _line in _f:
                        _line = _line.strip()
                        if _line and not _line.startswith("#") and "=" in _line:
                            _k, _, _v = _line.partition("=")
                            os.environ.setdefault(_k.strip(), _v.strip())
            except OSError:
                pass

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
    stream=sys.stderr,
)
log = logging.getLogger("clickup")

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------
API_BASE = "https://api.clickup.com/api/v2"
PRIORITY_MAP = {1: "Urgent", 2: "High", 3: "Normal", 4: "Low"}


def _load_assignee_map() -> Dict[str, int]:
    """Parse CRM_ASSIGNEES env var (JSON) into a lowercase-keyed id map."""
    raw = os.getenv("CRM_ASSIGNEES", "").strip()
    if not raw:
        return {}
    try:
        parsed = json.loads(raw)
        if isinstance(parsed, dict):
            return {str(k).lower(): int(v) for k, v in parsed.items()}
    except (json.JSONDecodeError, ValueError, TypeError) as e:
        log.warning("CRM_ASSIGNEES is set but could not be parsed as JSON: %s", e)
    return {}


# ============================================================================
# ClickUp API Client
# ============================================================================

class ClickUpClient:
    """ClickUp API v2 client with pagination, retry, and rate-limit handling."""

    def __init__(self, token: Optional[str] = None, team_id: Optional[str] = None):
        self.token = token or os.getenv("CLICKUP_ACCESS_TOKEN", "")
        self.team_id = team_id or os.getenv("CRM_WORKSPACE_ID", "")
        self.default_folder_id = os.getenv("CRM_PARENT_FOLDER_ID", "")
        self.default_assignee = os.getenv("CRM_DEFAULT_ASSIGNEE", "").strip()
        self._assignee_map = _load_assignee_map()

        if not self.token:
            raise RuntimeError(
                "CLICKUP_ACCESS_TOKEN not set. Add it to your environment or .env file."
            )

        # Resolve team_id lazily if not provided — use the first workspace.
        if not self.team_id:
            try:
                workspaces = self.get_workspaces()
                if workspaces:
                    self.team_id = str(workspaces[0].get("id", ""))
            except Exception as e:  # noqa: BLE001
                log.warning("Could not auto-resolve CRM_WORKSPACE_ID: %s", e)

    def _request(self, method: str, path: str, params: Optional[Dict] = None,
                 body: Optional[Dict] = None, retries: int = 3) -> Any:
        """Centralized HTTP request with rate limit handling and exponential backoff."""
        url = f"{API_BASE}{path}"
        if params:
            # Handle list params (e.g., statuses[])
            query_parts = []
            for k, v in params.items():
                if isinstance(v, list):
                    for item in v:
                        query_parts.append(f"{k}={urllib.parse.quote(str(item))}")
                elif v is not None:
                    query_parts.append(f"{k}={urllib.parse.quote(str(v))}")
            if query_parts:
                url += "?" + "&".join(query_parts)

        headers = {
            "Authorization": self.token,
            "Content-Type": "application/json",
        }

        for attempt in range(retries):
            try:
                data = json.dumps(body).encode() if body else None
                req = urllib.request.Request(url, data=data, headers=headers, method=method)
                with urllib.request.urlopen(req, timeout=30) as resp:
                    text = resp.read().decode()
                    return json.loads(text) if text else {}
            except urllib.error.HTTPError as e:
                if e.code == 429:
                    reset = e.headers.get("X-RateLimit-Reset")
                    if reset:
                        try:
                            wait = max(float(reset) - time.time(), 1)
                        except (TypeError, ValueError):
                            wait = 2 ** (attempt + 1)
                    else:
                        wait = 2 ** (attempt + 1)
                    log.warning("Rate limited. Waiting %.1fs...", wait)
                    time.sleep(wait)
                    continue
                body_text = e.read().decode() if e.fp else ""
                log.error("HTTP %d: %s — %s", e.code, e.reason, body_text[:300])
                raise
            except Exception as e:
                if attempt < retries - 1:
                    log.warning("Request error (attempt %d/%d): %s", attempt + 1, retries, e)
                    time.sleep(2 ** attempt)
                    continue
                raise

        raise RuntimeError(f"Failed after {retries} retries")

    # --- Workspace ---

    def get_workspaces(self) -> List[Dict]:
        return self._request("GET", "/team")["teams"]

    # --- Spaces ---

    def get_spaces(self, team_id: Optional[str] = None, archived: bool = False) -> List[Dict]:
        tid = team_id or self.team_id
        if not tid:
            raise RuntimeError("No workspace/team id available. Set CRM_WORKSPACE_ID.")
        return self._request("GET", f"/team/{tid}/space",
                             params={"archived": str(archived).lower()})["spaces"]

    # --- Folders ---

    def get_folders(self, space_id: str, archived: bool = False) -> List[Dict]:
        return self._request("GET", f"/space/{space_id}/folder",
                             params={"archived": str(archived).lower()})["folders"]

    # --- Lists ---

    def get_lists(self, folder_id: str, archived: bool = False) -> List[Dict]:
        return self._request("GET", f"/folder/{folder_id}/list",
                             params={"archived": str(archived).lower()})["lists"]

    def get_folderless_lists(self, space_id: str, archived: bool = False) -> List[Dict]:
        return self._request("GET", f"/space/{space_id}/list",
                             params={"archived": str(archived).lower()})["lists"]

    # --- Tasks ---

    def create_task(self, list_id: str, name: str, **fields) -> Dict:
        return self._request("POST", f"/list/{list_id}/task",
                             body={"name": name, **fields})

    def get_task(self, task_id: str, include_subtasks: bool = False) -> Dict:
        return self._request("GET", f"/task/{task_id}",
                             params={"include_subtasks": str(include_subtasks).lower()})

    def update_task(self, task_id: str, **fields) -> Dict:
        return self._request("PUT", f"/task/{task_id}", body=fields)

    def get_tasks(self, list_id: str, page: int = 0, include_closed: bool = True,
                  **filters) -> List[Dict]:
        params: Dict[str, Any] = {"page": page, "include_closed": str(include_closed).lower()}
        # Handle array filters
        for key in ["statuses[]", "assignees[]", "tags[]"]:
            if key in filters:
                params[key] = filters.pop(key)
        params.update(filters)
        return self._request("GET", f"/list/{list_id}/task", params=params).get("tasks", [])

    def get_all_tasks(self, list_id: str, **filters) -> List[Dict]:
        """Paginate through every task in a list."""
        all_tasks: List[Dict] = []
        page = 0
        while True:
            batch = self.get_tasks(list_id, page=page, **filters)
            all_tasks.extend(batch)
            if len(batch) < 100:
                break
            page += 1
        return all_tasks

    def search_tasks(self, team_id: Optional[str] = None,
                     list_ids: Optional[List[str]] = None,
                     statuses: Optional[List[str]] = None,
                     assignees: Optional[List[str]] = None,
                     tags: Optional[List[str]] = None,
                     include_closed: bool = True,
                     page: int = 0) -> List[Dict]:
        tid = team_id or self.team_id
        if not tid:
            raise RuntimeError("No workspace/team id available. Set CRM_WORKSPACE_ID.")
        params: Dict[str, Any] = {
            "page": page,
            "include_closed": str(include_closed).lower(),
        }
        if list_ids:
            params["list_ids[]"] = list_ids
        if statuses:
            params["statuses[]"] = statuses
        if assignees:
            params["assignees[]"] = assignees
        if tags:
            params["tags[]"] = tags
        return self._request("GET", f"/team/{tid}/task", params=params).get("tasks", [])

    # --- Attachments ---

    def upload_attachment(self, task_id: str, file_path: str,
                          filename: Optional[str] = None) -> Dict:
        """Upload a file attachment to a task (multipart/form-data)."""
        path = Path(file_path)
        if not path.exists():
            raise FileNotFoundError(f"File not found: {file_path}")
        fname = filename or path.name
        boundary = f"----CRMBoundary{int(time.time() * 1000)}"
        body_parts = []
        body_parts.append(f"--{boundary}".encode())
        body_parts.append(
            f'Content-Disposition: form-data; name="attachment"; filename="{fname}"'.encode()
        )
        # Guess content type
        ext = path.suffix.lower()
        ct_map = {".html": "text/html", ".pdf": "application/pdf",
                  ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png",
                  ".json": "application/json", ".csv": "text/csv", ".txt": "text/plain",
                  ".md": "text/markdown"}
        content_type = ct_map.get(ext, "application/octet-stream")
        body_parts.append(f"Content-Type: {content_type}".encode())
        body_parts.append(b"")
        body_parts.append(path.read_bytes())
        body_parts.append(f"--{boundary}--".encode())
        body = b"\r\n".join(body_parts)

        url = f"{API_BASE}/task/{task_id}/attachment"
        headers = {
            "Authorization": self.token,
            "Content-Type": f"multipart/form-data; boundary={boundary}",
        }
        req = urllib.request.Request(url, data=body, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                return json.loads(resp.read().decode())
        except urllib.error.HTTPError as e:
            body_text = e.read().decode() if e.fp else ""
            log.error("Attachment upload failed — HTTP %d: %s", e.code, body_text[:300])
            raise

    # --- Custom Fields ---

    def get_list_fields(self, list_id: str) -> List[Dict]:
        return self._request("GET", f"/list/{list_id}/field").get("fields", [])

    def set_custom_field(self, task_id: str, field_id: str, value: Any,
                         value_options: Optional[Dict] = None) -> Dict:
        body: Dict[str, Any] = {"value": value}
        if value_options:
            body["value_options"] = value_options
        return self._request("POST", f"/task/{task_id}/field/{field_id}", body=body)

    def resolve_field_id(self, list_id: str, field_name: str) -> str:
        fields = self.get_list_fields(list_id)
        for f in fields:
            if f["name"].lower() == field_name.lower():
                return f["id"]
        raise ValueError(f"Custom field '{field_name}' not found in list {list_id}")

    # --- Assignee resolution ---

    def resolve_assignees(self, names: List[str], team_id: Optional[str] = None) -> List[int]:
        """Map a list of names (or the literal string "me") to ClickUp user IDs.

        Resolution order for each name:
            1. CRM_ASSIGNEES env var (JSON map of name → id)
            2. "me" is redirected to CRM_DEFAULT_ASSIGNEE if set
            3. Workspace member lookup (username, email prefix, or "First L" pattern)
        """
        tid = team_id or self.team_id
        if not tid:
            raise RuntimeError("No workspace/team id available. Set CRM_WORKSPACE_ID.")

        # Build the workspace member map (lazy — only fetched when needed).
        name_map: Dict[str, int] = {}
        workspaces_fetched = False

        def _ensure_workspace_map():
            nonlocal workspaces_fetched
            if workspaces_fetched:
                return
            workspaces = self.get_workspaces()
            ws = next((w for w in workspaces if str(w["id"]) == str(tid)), None)
            if not ws:
                raise ValueError(f"Workspace {tid} not found")
            for m in ws.get("members", []):
                u = m.get("user", {})
                uid = u.get("id")
                if uid is None:
                    continue
                uname = u.get("username")
                if uname:
                    name_map[uname.lower()] = uid
                email = u.get("email", "")
                if email:
                    name_map[email.split("@")[0].lower()] = uid
                full_name = (uname or "").strip()
                if full_name:
                    name_map[full_name.lower()] = uid
                    parts = full_name.lower().split()
                    if len(parts) >= 2:
                        # "First L" pattern (e.g. "alex p" matches "Alex Parker")
                        name_map[f"{parts[0]} {parts[-1][0]}"] = uid
            workspaces_fetched = True

        result: List[int] = []
        for raw_name in names:
            n = str(raw_name).strip()
            lookup = n.lower()

            # 1. "me" → CRM_DEFAULT_ASSIGNEE (if set)
            if lookup == "me" and self.default_assignee:
                lookup = self.default_assignee.lower()

            # 2. env-provided assignee map
            if lookup in self._assignee_map:
                result.append(self._assignee_map[lookup])
                continue

            # 3. workspace member lookup
            _ensure_workspace_map()
            uid = name_map.get(lookup)
            if uid is None:
                raise ValueError(
                    f"User '{raw_name}' not found. "
                    f"Tried CRM_ASSIGNEES env var and workspace members. "
                    f"Available workspace names: {sorted(name_map.keys())}"
                )
            result.append(uid)
        return result

    # --- Hierarchy ---

    def get_full_hierarchy(self, team_id: Optional[str] = None) -> Dict:
        """Return {"team_id": ..., "spaces": [{"folders": [{"lists": [...]}], "folderless_lists": [...]}]}."""
        tid = team_id or self.team_id
        if not tid:
            raise RuntimeError("No workspace/team id available. Set CRM_WORKSPACE_ID.")
        result: Dict[str, Any] = {"team_id": tid, "spaces": []}
        spaces = self.get_spaces(tid)
        for space in spaces:
            space_data: Dict[str, Any] = {
                "id": space["id"],
                "name": space["name"],
                "folders": [],
                "folderless_lists": [],
            }
            # Folders + their lists
            folders = self.get_folders(space["id"])
            for folder in folders:
                folder_data: Dict[str, Any] = {
                    "id": folder["id"],
                    "name": folder["name"],
                    "lists": [],
                }
                lists = folder.get("lists", [])
                for lst in lists:
                    folder_data["lists"].append({
                        "id": lst["id"],
                        "name": lst["name"],
                        "task_count": lst.get("task_count", 0),
                    })
                space_data["folders"].append(folder_data)
            # Folderless lists
            fl_lists = self.get_folderless_lists(space["id"])
            for lst in fl_lists:
                space_data["folderless_lists"].append({
                    "id": lst["id"],
                    "name": lst["name"],
                    "task_count": lst.get("task_count", 0),
                })
            result["spaces"].append(space_data)
        return result


# ============================================================================
# CLI — Display Helpers
# ============================================================================

def print_json(data: Any):
    print(json.dumps(data, indent=2, default=str))


def print_hierarchy(hierarchy: Dict):
    """Pretty-print the workspace hierarchy tree."""
    print(f"\nWorkspace (team_id: {hierarchy['team_id']})")
    for space in hierarchy["spaces"]:
        print(f"  Space: {space['name']} (id: {space['id']})")
        for folder in space["folders"]:
            print(f"    Folder: {folder['name']} (id: {folder['id']})")
            for lst in folder["lists"]:
                print(f"      List: {lst['name']} (id: {lst['id']}, tasks: {lst['task_count']})")
        for lst in space["folderless_lists"]:
            print(f"    List (no folder): {lst['name']} (id: {lst['id']}, tasks: {lst['task_count']})")
    print()


def print_tasks(tasks: List[Dict]):
    """Pretty-print a list of tasks."""
    if not tasks:
        print("No tasks found.")
        return
    for t in tasks:
        status = t.get("status", {}).get("status", "?")
        priority = t.get("priority")
        p_label = ""
        if priority and priority.get("id"):
            try:
                p_label = f" [{PRIORITY_MAP.get(int(priority['id']), '?')}]"
            except (TypeError, ValueError):
                p_label = ""
        assignees = ", ".join(a.get("username", "?") for a in t.get("assignees", []))
        due = ""
        if t.get("due_date"):
            try:
                due = f" due:{datetime.fromtimestamp(int(t['due_date']) / 1000).strftime('%Y-%m-%d')}"
            except (TypeError, ValueError):
                due = ""
        tags = ", ".join(tag["name"] for tag in t.get("tags", []))
        tag_str = f" #{tags}" if tags else ""

        print(f"  [{status}]{p_label} {t['name']} (id: {t['id']})")
        if assignees:
            print(f"    assignees: {assignees}")
        if due or tag_str:
            print(f"    {due.strip()}{tag_str}")
        url = t.get("url", "")
        if url:
            print(f"    {url}")


# ============================================================================
# CLI — Main
# ============================================================================

def main():
    parser = argparse.ArgumentParser(
        description="ClickUp CRM adapter CLI (blueprint default).",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    sub = parser.add_subparsers(dest="command", required=True)

    # --- workspaces ---
    sub.add_parser("workspaces", help="List all accessible workspaces")

    # --- spaces ---
    sub.add_parser("spaces", help="List spaces in the workspace")

    # --- folders ---
    p_folders = sub.add_parser("folders", help="List folders in a space")
    p_folders.add_argument("--space-id", required=True)

    # --- lists ---
    p_lists = sub.add_parser("lists", help="List lists in a folder or space")
    p_lists.add_argument("--folder-id", help="Get lists in a folder")
    p_lists.add_argument("--space-id", help="Get folderless lists in a space")

    # --- hierarchy ---
    sub.add_parser("hierarchy", help="Print full workspace hierarchy tree")

    # --- create ---
    p_create = sub.add_parser("create", help="Create a task")
    p_create.add_argument("--list-id", required=True)
    p_create.add_argument("--name", required=True)
    p_create.add_argument("--description", default=None)
    p_create.add_argument("--markdown-description", default=None)
    p_create.add_argument("--priority", type=int, choices=[1, 2, 3, 4], default=None,
                          help="1=Urgent, 2=High, 3=Normal, 4=Low")
    p_create.add_argument("--assignees", nargs="+", default=None,
                          help="Names to assign (resolved via CRM_ASSIGNEES + workspace members)")
    p_create.add_argument("--tags", nargs="+", default=None)
    p_create.add_argument("--status", default=None)
    p_create.add_argument("--due-date", default=None, help="Due date as YYYY-MM-DD")
    p_create.add_argument("--parent", default=None, help="Parent task ID (creates subtask)")

    # --- get ---
    p_get = sub.add_parser("get", help="Get a single task by ID")
    p_get.add_argument("--task-id", required=True)
    p_get.add_argument("--subtasks", action="store_true")

    # --- update ---
    p_update = sub.add_parser("update", help="Update a task")
    p_update.add_argument("--task-id", required=True)
    p_update.add_argument("--name", default=None)
    p_update.add_argument("--description", default=None)
    p_update.add_argument("--status", default=None)
    p_update.add_argument("--priority", type=int, choices=[1, 2, 3, 4], default=None)
    p_update.add_argument("--due-date", default=None, help="YYYY-MM-DD or 'clear'")
    p_update.add_argument("--add-assignees", nargs="+", default=None, help="Names to add")
    p_update.add_argument("--remove-assignees", nargs="+", default=None, help="Names to remove")

    # --- tasks ---
    p_tasks = sub.add_parser("tasks", help="List tasks in a list")
    p_tasks.add_argument("--list-id", required=True)
    p_tasks.add_argument("--statuses", nargs="+", default=None)
    p_tasks.add_argument("--tags", nargs="+", default=None)
    p_tasks.add_argument("--include-closed", action="store_true", default=False)
    p_tasks.add_argument("--json", action="store_true", help="Output raw JSON")

    # --- search ---
    p_search = sub.add_parser("search", help="Search tasks across workspace")
    p_search.add_argument("--list-ids", nargs="+", default=None)
    p_search.add_argument("--statuses", nargs="+", default=None)
    p_search.add_argument("--tags", nargs="+", default=None)
    p_search.add_argument("--assignees", nargs="+", default=None, help="Names")
    p_search.add_argument("--include-closed", action="store_true", default=False)
    p_search.add_argument("--json", action="store_true", help="Output raw JSON")

    args = parser.parse_args()

    client = ClickUpClient()

    if args.command == "workspaces":
        workspaces = client.get_workspaces()
        for ws in workspaces:
            members = ", ".join(
                m["user"].get("username") or m["user"].get("email", "?")
                for m in ws.get("members", [])[:5]
            )
            print(f"  {ws['name']} (id: {ws['id']}) — members: {members}")

    elif args.command == "spaces":
        spaces = client.get_spaces()
        for s in spaces:
            print(f"  {s['name']} (id: {s['id']}, private: {s.get('private', False)})")

    elif args.command == "folders":
        folders = client.get_folders(args.space_id)
        for f in folders:
            list_names = ", ".join(l["name"] for l in f.get("lists", []))
            print(f"  {f['name']} (id: {f['id']}) — lists: {list_names or 'none'}")

    elif args.command == "lists":
        if args.folder_id:
            lists = client.get_lists(args.folder_id)
        elif args.space_id:
            lists = client.get_folderless_lists(args.space_id)
        else:
            log.error("Provide either --folder-id or --space-id")
            sys.exit(1)
        for lst in lists:
            print(f"  {lst['name']} (id: {lst['id']}, tasks: {lst.get('task_count', 0)})")

    elif args.command == "hierarchy":
        hierarchy = client.get_full_hierarchy()
        print_hierarchy(hierarchy)

    elif args.command == "create":
        fields: Dict[str, Any] = {}
        if args.description:
            fields["description"] = args.description
        if args.markdown_description:
            fields["markdown_description"] = args.markdown_description
        if args.priority:
            fields["priority"] = args.priority
        if args.tags:
            fields["tags"] = args.tags
        if args.status:
            fields["status"] = args.status
        if args.parent:
            fields["parent"] = args.parent
        if args.due_date:
            dt = datetime.strptime(args.due_date, "%Y-%m-%d")
            fields["due_date"] = int(dt.timestamp() * 1000)
            fields["due_date_time"] = False
        if args.assignees:
            user_ids = client.resolve_assignees(args.assignees)
            fields["assignees"] = user_ids

        task = client.create_task(args.list_id, args.name, **fields)
        log.info("Created task: %s (id: %s)", task.get("name"), task.get("id"))
        log.info("URL: %s", task.get("url", ""))
        print_json(task)

    elif args.command == "get":
        task = client.get_task(args.task_id, include_subtasks=args.subtasks)
        print_json(task)

    elif args.command == "update":
        fields: Dict[str, Any] = {}
        if args.name:
            fields["name"] = args.name
        if args.description:
            fields["description"] = args.description
        if args.status:
            fields["status"] = args.status
        if args.priority:
            fields["priority"] = args.priority
        if args.due_date:
            if args.due_date == "clear":
                fields["due_date"] = None
            else:
                dt = datetime.strptime(args.due_date, "%Y-%m-%d")
                fields["due_date"] = int(dt.timestamp() * 1000)
                fields["due_date_time"] = False
        if args.add_assignees or args.remove_assignees:
            assignee_update: Dict[str, List[int]] = {}
            if args.add_assignees:
                assignee_update["add"] = client.resolve_assignees(args.add_assignees)
            if args.remove_assignees:
                assignee_update["rem"] = client.resolve_assignees(args.remove_assignees)
            fields["assignees"] = assignee_update

        if not fields:
            log.error("No fields to update. Provide at least one of: --name, --status, --priority, --due-date, etc.")
            sys.exit(1)

        task = client.update_task(args.task_id, **fields)
        log.info("Updated task: %s (id: %s)", task.get("name"), task.get("id"))
        print_json(task)

    elif args.command == "tasks":
        filters: Dict[str, Any] = {}
        if args.statuses:
            filters["statuses[]"] = args.statuses
        if args.tags:
            filters["tags[]"] = args.tags
        tasks = client.get_all_tasks(args.list_id, include_closed=args.include_closed, **filters)
        if args.json:
            print_json(tasks)
        else:
            print(f"\n{len(tasks)} tasks in list {args.list_id}:")
            print_tasks(tasks)

    elif args.command == "search":
        assignee_ids = None
        if args.assignees:
            assignee_ids = [str(i) for i in client.resolve_assignees(args.assignees)]
        tasks = client.search_tasks(
            list_ids=args.list_ids,
            statuses=args.statuses,
            tags=args.tags,
            assignees=assignee_ids,
            include_closed=args.include_closed,
        )
        if args.json:
            print_json(tasks)
        else:
            print(f"\n{len(tasks)} tasks found:")
            print_tasks(tasks)

    else:
        parser.print_help()


if __name__ == "__main__":
    main()
