"""Pipeline helpers — DB access, LLM calls, environment loading.

Swap the DB provider by replacing `_supabase_client()` and the query bodies.
Swap the LLM by replacing `call_sonnet()` with your provider's equivalent.

Imports assumed by the rest of the pipeline:
    load_client_context, update_onboarding_status, update_onboarding_field,
    call_sonnet, fmt_context, load_env, PROJECT_ROOT
"""

import os
import json
from pathlib import Path
from typing import Any, Dict, Optional, cast
from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[1]

# Models — override via env vars if these IDs change.
SONNET_MODEL = os.getenv("ONBOARD_SONNET_MODEL", "claude-sonnet-4-20250514")
OPUS_MODEL = os.getenv("ONBOARD_OPUS_MODEL", "claude-opus-4-20250514")

# Supabase project ref — pulled from env so the blueprint stays provider-agnostic.
SUPABASE_PROJECT_REF = os.environ.get("SUPABASE_PROJECT_REF", "")

_env_loaded = False
_supabase_instance = None
_anthropic_client = None


def load_env():
    """Load environment variables from the repo-root .env file (idempotent)."""
    global _env_loaded
    if not _env_loaded:
        load_dotenv(PROJECT_ROOT / ".env")
        _env_loaded = True


def _supabase_client():
    """Return a memoized Supabase client. Replace this to swap DB providers."""
    global _supabase_instance
    if _supabase_instance is None:
        load_env()
        from supabase import create_client
        _supabase_instance = create_client(
            os.environ["AGENCY_RESOURCES_SUPABASE_URL"],
            os.environ["AGENCY_RESOURCES_SERVICE_KEY"],
        )
    return _supabase_instance


# Backwards-compatible alias used by some step files.
get_supabase = _supabase_client


def get_anthropic():
    """Return a memoized Anthropic client."""
    global _anthropic_client
    if _anthropic_client is None:
        load_env()
        from anthropic import Anthropic
        _anthropic_client = Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
    return _anthropic_client


# ---------------------------------------------------------------------------
# Client context loader
# ---------------------------------------------------------------------------

def load_client_context(client_id: str) -> dict:
    """Load all client data from the 3 blueprint tables into a single dict.

    Tables read:
        - clients
        - client_onboarding (latest row by updated_at)
        - client_offers (ordered by rank)
    """
    sb = _supabase_client()

    client = sb.table("clients").select("*").eq("id", client_id).single().execute()

    onboarding = (
        sb.table("client_onboarding")
        .select("*")
        .eq("client_id", client_id)
        .order("updated_at", desc=True)
        .limit(1)
        .execute()
    )
    ob: Optional[Dict[str, Any]] = (
        cast(Dict[str, Any], onboarding.data[0]) if onboarding.data else None
    )

    offers = (
        sb.table("client_offers")
        .select("*")
        .eq("client_id", client_id)
        .order("rank")
        .execute()
    )

    # Optional: merge DB offers with a richer cached file if present.
    db_offers = offers.data or []
    tmp_offers_path = PROJECT_ROOT / ".tmp" / "offers" / f"{client_id}.json"
    if tmp_offers_path.exists():
        try:
            rich_offers = json.loads(tmp_offers_path.read_text(encoding="utf-8"))
            if rich_offers and len(rich_offers) >= len(db_offers):
                db_offers = rich_offers
        except Exception:
            pass

    client_row: Dict[str, Any] = cast(Dict[str, Any], client.data) if client.data else {}

    return {
        "client": client_row,
        "onboarding": ob,
        "form_data": ob.get("form_data") if ob else None,
        "intelligence": ob.get("intelligence") if ob else None,
        "transcript_summary": ob.get("transcript_summary") if ob else None,
        "icp_research": ob.get("icp_research") if ob else None,
        "foundational_copy": ob.get("foundational_copy") if ob else None,
        "offers": db_offers,
        "company_name": client_row.get("company_name", "Unknown"),
    }


# ---------------------------------------------------------------------------
# LLM helpers — pure wrappers. Brand voice / style rules belong in
# config/*.prompt.md files loaded by step scripts, NOT baked in here.
# ---------------------------------------------------------------------------

def _parse_json_response(text: str) -> dict:
    """Parse JSON from an LLM response, stripping markdown fences if present."""
    t = text.strip()
    if t.startswith("```"):
        t = t.split("\n", 1)[1] if "\n" in t else t[3:]
    if t.endswith("```"):
        t = t[:-3]
    t = t.strip()
    if t.startswith("json"):
        t = t[4:].strip()
    return json.loads(t)


def _extract_text(resp: Any) -> str:
    """Return the text of the first text block in an Anthropic response."""
    for block in resp.content:
        if getattr(block, "type", None) == "text":
            return block.text
    return ""


def call_sonnet(system: str, user: str, max_tokens: int = 4096) -> str:
    """Pure Sonnet wrapper. Pass your full system prompt in — no rules baked in."""
    client = get_anthropic()
    resp = client.messages.create(
        model=SONNET_MODEL,
        max_tokens=max_tokens,
        system=system,
        messages=[{"role": "user", "content": user}],
    )
    return _extract_text(resp)


def call_opus(system: str, user: str, max_tokens: int = 8192) -> str:
    """Pure Opus wrapper. Pass your full system prompt in — no rules baked in."""
    client = get_anthropic()
    resp = client.messages.create(
        model=OPUS_MODEL,
        max_tokens=max_tokens,
        system=system,
        messages=[{"role": "user", "content": user}],
    )
    return _extract_text(resp)


def call_sonnet_json(system: str, user: str, max_tokens: int = 4096) -> dict:
    raw = call_sonnet(
        system,
        user + "\n\nRespond ONLY with valid JSON. No markdown fences, no explanation.",
        max_tokens,
    )
    return _parse_json_response(raw)


def call_opus_json(system: str, user: str, max_tokens: int = 8192) -> dict:
    raw = call_opus(
        system,
        user + "\n\nRespond ONLY with valid JSON. No markdown fences, no explanation.",
        max_tokens,
    )
    return _parse_json_response(raw)


def call_sonnet_consensus(system: str, user: str, n: int = 3, max_tokens: int = 4096) -> list[dict]:
    """Run n parallel Sonnet JSON calls and return all results for consensus."""
    from concurrent.futures import ThreadPoolExecutor, as_completed
    results = []
    with ThreadPoolExecutor(max_workers=n) as pool:
        futures = [pool.submit(call_sonnet_json, system, user, max_tokens) for _ in range(n)]
        for f in as_completed(futures):
            try:
                results.append(f.result())
            except Exception:
                pass
    return results


# ---------------------------------------------------------------------------
# Form data helpers
# ---------------------------------------------------------------------------

def form_val(form_data, label_fragment: str, default: str = "") -> str:
    """Extract a value from form_data (list-of-dicts from form tools, or flat dict).

    List-of-dicts format: [{"label": "Target Industries", "value": "SaaS"}, ...]
    Flat dict:            {"target_industries": "SaaS", ...}
    """
    if isinstance(form_data, dict):
        return form_data.get(label_fragment, default)
    if isinstance(form_data, list):
        frag = label_fragment.lower()
        for field in form_data:
            if isinstance(field, dict) and frag in (field.get("label") or "").lower():
                return field.get("value") or default
    return default


# ---------------------------------------------------------------------------
# Supabase write helpers
# ---------------------------------------------------------------------------

def update_onboarding_status(client_id: str, status: str):
    """Update client_onboarding.status for a given client."""
    sb = _supabase_client()
    sb.table("client_onboarding").update({"status": status}).eq(
        "client_id", client_id
    ).execute()


def update_onboarding_field(client_id: str, field: str, value):
    """Update one column on client_onboarding. Warns (not raises) if the column is missing."""
    sb = _supabase_client()
    try:
        sb.table("client_onboarding").update({field: value}).eq(
            "client_id", client_id
        ).execute()
    except Exception as e:
        err = str(e)
        if "42703" in err or "PGRST204" in err or "does not exist" in err or "could not find" in err.lower():
            print(f"  WARNING: Column '{field}' missing on client_onboarding. "
                  f"Run: ALTER TABLE client_onboarding ADD COLUMN {field} jsonb;")
        else:
            raise


# ---------------------------------------------------------------------------
# Context formatting for LLM prompts
# ---------------------------------------------------------------------------

def fmt_context(ctx: dict) -> str:
    """Format client context as readable text for injection into LLM prompts."""
    parts = []
    c = ctx.get("client") or {}
    ob = ctx.get("onboarding") or {}

    parts.append(f"COMPANY: {c.get('company_name', 'Unknown')}")
    if c.get("website"):
        parts.append(f"WEBSITE: {c['website']}")
    if c.get("industry"):
        parts.append(f"INDUSTRY: {c['industry']}")

    for field in [
        "contact_name", "contact_email", "contact_phone",
        "target_industries", "target_titles", "tone",
        "sending_persona", "reply_handling", "scheduling_link",
        "existing_database_details",
    ]:
        val = ob.get(field)
        if val:
            parts.append(f"{field.upper().replace('_', ' ')}: {val}")

    fd = ctx.get("form_data")
    if fd:
        parts.append(f"\nFULL FORM DATA:\n{json.dumps(fd, indent=2)}")

    intel = ctx.get("intelligence")
    if intel:
        parts.append(f"\nINTELLIGENCE DATA:\n{json.dumps(intel, indent=2)}")

    ts = ctx.get("transcript_summary")
    if ts:
        parts.append(f"\nTRANSCRIPT SUMMARY:\n{json.dumps(ts, indent=2)}")

    icp = ctx.get("icp_research")
    if icp:
        parts.append(f"\nICP RESEARCH:\n{json.dumps(icp, indent=2)}")

    fc = ctx.get("foundational_copy")
    if fc:
        parts.append(f"\nFOUNDATIONAL COPY / VOICE RESEARCH:\n{json.dumps(fc, indent=2)}")

    return "\n".join(parts)
