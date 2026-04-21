#!/usr/bin/env python3
"""
Tally Webhook Handler — Process onboarding form submissions and write to Supabase.

This is the default form-capture reference for the client-onboarding-blueprint. It
receives a Tally webhook payload, maps Tally form fields onto the blueprint schema,
upserts the client into `clients`, and inserts a row into `client_onboarding`
(see `/schema.sql`).

Swapping providers:
    Replace this file with a handler that produces the same record shape. Common
    alternatives: GoHighLevel, Typeform, Jotform, HubSpot Forms, plain webhooks.
    As long as your handler writes to `clients` + `client_onboarding` with the
    columns defined in `/schema.sql`, the rest of the pipeline is unchanged.

Expected Tally field labels (case-insensitive, multiple aliases accepted):
    - "Website URL" / "Website" / "Company Website"        -> clients.website
    - "Company Name" / "Business Name"                     -> clients.company_name
    - "Primary Contact Name" / "Contact Name" / "Your Name"-> client_onboarding.contact_name
    - "Primary Contact Email" / "Contact Email" / "Email"  -> client_onboarding.contact_email
    - "Primary Contact Phone" / "Contact Phone" / "Phone"  -> client_onboarding.contact_phone
    - "Target Industries" / "Industries"                   -> client_onboarding.target_industries
    - "Target Titles" / "Titles" / "Decision-Maker Titles" -> client_onboarding.target_titles
    - "Preferred Tone" / "Tone" / "Tone Of Voice"          -> client_onboarding.tone
    - "Sending Persona" / "Persona"                        -> client_onboarding.sending_persona
    - "Reply Handling" / "How should we handle replies?"   -> client_onboarding.reply_handling
    - "Scheduling Link" / "Calendar Link" / "Calendly Link"-> client_onboarding.scheduling_link
    - "Existing Database" / related aliases                -> client_onboarding.existing_database_details

    The full, untransformed Tally `fields` array is also stored in
    `client_onboarding.form_data` (JSONB) so you can recover any field you didn't map.

Usage modes:
    # 1. Webhook mode (stdin) — ideal for serverless / edge runtimes
    echo '{"eventType": "FORM_RESPONSE", ...}' | python3 webhook_handler.py

    # 2. File mode
    python3 webhook_handler.py --file submission.json

    # 3. Fetch latest submission from Tally API (requires TALLY_API_KEY)
    python3 webhook_handler.py --fetch-latest

    # 4. Fetch a specific submission by ID
    python3 webhook_handler.py --submission-id "abc123"

    # 5. Dry run — parse + display without writing to Supabase
    python3 webhook_handler.py --file submission.json --dry-run

Environment variables:
    AGENCY_RESOURCES_SUPABASE_URL   - Supabase project URL
    AGENCY_RESOURCES_SERVICE_KEY    - Supabase service-role key (writes)
    SUPABASE_PROJECT_REF            - Optional; project ref for logging/DDL
    TALLY_API_KEY                   - Required only for --fetch-latest / --submission-id
    TALLY_FORM_ID                   - The Tally form ID to fetch from / default for logging
    TALLY_WEBHOOK_SECRET            - Optional; if set, incoming webhooks are verified
"""

import os
import sys
import json
import argparse
import hmac
import hashlib
import base64
import re
from datetime import datetime, timezone
from typing import Dict, Optional, Any, List
from urllib.parse import urlparse


# ============================================
# CONFIG — env vars only, no hardcoded secrets
# ============================================

SUPABASE_URL = os.environ.get("AGENCY_RESOURCES_SUPABASE_URL", "")
SUPABASE_SERVICE_KEY = os.environ.get("AGENCY_RESOURCES_SERVICE_KEY", "")
SUPABASE_PROJECT_REF = os.environ.get("SUPABASE_PROJECT_REF", "")

TALLY_API_KEY = os.environ.get("TALLY_API_KEY", "")
TALLY_FORM_ID = os.environ.get("TALLY_FORM_ID", "")
TALLY_API_BASE = "https://api.tally.so"
TALLY_WEBHOOK_SECRET = os.environ.get("TALLY_WEBHOOK_SECRET", "")


# ============================================
# FIELD LABEL MAPPINGS
# Maps Tally field labels (case-insensitive) to blueprint schema columns.
# Keys are lowercase versions of the labels Tally will send.
# ============================================

LABEL_TO_COLUMN = {
    # Company Info
    "website url": "website",
    "website": "website",
    "company website": "website",
    "company name": "company_name",
    "business name": "company_name",
    "one-sentence description": "company_name",

    # Primary Contact
    "primary contact name": "contact_name",
    "contact name": "contact_name",
    "your name": "contact_name",
    "primary contact email": "contact_email",
    "contact email": "contact_email",
    "email": "contact_email",
    "primary contact phone": "contact_phone",
    "contact phone": "contact_phone",
    "phone": "contact_phone",
    "phone number": "contact_phone",

    # ICP & Targeting
    "target industries": "target_industries",
    "industries": "target_industries",
    "what industries do you target?": "target_industries",
    "target titles": "target_titles",
    "titles": "target_titles",
    "what titles do you target?": "target_titles",
    "decision-maker titles": "target_titles",

    # Copy & Tone
    "preferred tone": "tone",
    "tone": "tone",
    "what tone do you prefer?": "tone",
    "tone of voice": "tone",

    # Operations & Goals
    "scheduling link": "scheduling_link",
    "calendar link": "scheduling_link",
    "booking link": "scheduling_link",
    "cal.com link": "scheduling_link",
    "calendly link": "scheduling_link",
    "reply handling": "reply_handling",
    "how should we handle replies?": "reply_handling",
    "sending persona": "sending_persona",
    "persona": "sending_persona",
    "who should emails come from?": "sending_persona",

    # Database Reactivation
    "have an existing lead/prospect database?": "existing_database_details",
    "existing database": "existing_database_details",
    "do you have an existing database?": "existing_database_details",
    "existing lead database": "existing_database_details",
}


# ============================================
# HELPERS
# ============================================

def _extract_domain(url: str) -> Optional[str]:
    """
    Extract a clean domain from a URL or email-like string.

    Examples:
        https://www.example.com/about -> example.com
        example.com -> example.com
        user@example.com -> example.com
    """
    if not url:
        return None

    url = url.strip()

    # Handle email addresses
    if "@" in url and "/" not in url:
        return url.split("@")[-1].lower()

    # Add scheme if missing so urlparse works
    if not url.startswith("http"):
        url = "https://" + url

    try:
        parsed = urlparse(url)
        domain = parsed.netloc or parsed.path.split("/")[0]
        # Strip www.
        domain = re.sub(r"^www\.", "", domain).lower()
        return domain if "." in domain else None
    except Exception:
        return None


def _slugify(value: str) -> str:
    """Turn a company name into a URL-safe slug: 'Acme Corp!' -> 'acme-corp'."""
    if not value:
        return ""
    slug = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")
    return slug[:60] or "client"


def _fields_to_dict(fields: List[Dict]) -> Dict[str, Any]:
    """
    Convert the Tally fields array into a label -> value dictionary.
    Uses lowercase labels as keys. If duplicate labels exist, later values win.
    """
    result = {}
    for field in fields:
        label = (field.get("label") or "").strip()
        if label:
            result[label.lower()] = field.get("value")
    return result


def _get_field_value(fields_dict: Dict[str, Any], *candidate_labels: str) -> Optional[Any]:
    """
    Look up a value from the fields dict using multiple candidate labels.
    Returns the first non-None, non-empty match.
    """
    for label in candidate_labels:
        val = fields_dict.get(label.lower())
        if val is not None and val != "":
            return val
    return None


def _derive_company_name(fields_dict: Dict[str, Any], domain: Optional[str]) -> Optional[str]:
    """
    Derive a company name from the form fields. Tries multiple strategies:
      1. Explicit "Company Name" / "Business Name" field
      2. "One-Sentence Description" (first phrase before common delimiters)
      3. Contact name + domain as fallback
    """
    # Strategy 1: explicit company name field
    explicit = _get_field_value(
        fields_dict,
        "company name",
        "business name",
        "company",
    )
    if explicit:
        return str(explicit).strip()

    # Strategy 2: one-sentence description — take meaningful portion
    description = _get_field_value(
        fields_dict,
        "one-sentence description",
        "one sentence description",
        "describe your company in one sentence",
    )
    if description:
        desc = str(description).strip()
        # Short enough -> likely already a company name
        if len(desc) <= 60:
            return desc
        # Otherwise take up to the first sentence/comma
        for sep in [".", ",", " - ", " — ", " – "]:
            if sep in desc:
                candidate = desc.split(sep)[0].strip()
                if len(candidate) >= 3:
                    return candidate
        return desc[:60].strip()

    # Strategy 3: fallback — contact name + domain
    contact = _get_field_value(fields_dict, "primary contact name", "contact name", "your name")
    if contact and domain:
        return f"{contact} ({domain})"
    if contact:
        return str(contact)
    if domain:
        return domain

    return None


def _stringify(value: Any) -> Optional[str]:
    """Convert a Tally field value to a string. Lists get joined, dicts get JSON-encoded."""
    if value is None:
        return None
    if isinstance(value, str):
        return value.strip() or None
    if isinstance(value, list):
        # Tally multi-select returns list of strings or list of dicts with 'value' key
        parts = []
        for item in value:
            if isinstance(item, dict):
                parts.append(str(item.get("value", item.get("name", ""))))
            else:
                parts.append(str(item))
        return ", ".join(p for p in parts if p) or None
    if isinstance(value, dict):
        return json.dumps(value)
    return str(value)


# ============================================
# WEBHOOK SIGNATURE VERIFICATION
# ============================================

def verify_tally_signature(raw_body: bytes, signature_header: str) -> bool:
    """
    Verify a Tally webhook signature. Tally signs the raw request body with an
    HMAC-SHA256 using the secret configured on the webhook, base64-encoded and
    sent via the `tally-signature` header.

    If `TALLY_WEBHOOK_SECRET` is not set, verification is skipped and this
    returns True (allowing callers to opt-out during local testing).
    """
    if not TALLY_WEBHOOK_SECRET:
        return True
    if not signature_header:
        return False

    digest = hmac.new(
        TALLY_WEBHOOK_SECRET.encode("utf-8"),
        raw_body,
        hashlib.sha256,
    ).digest()
    expected = base64.b64encode(digest).decode("utf-8")
    return hmac.compare_digest(expected, signature_header.strip())


# ============================================
# SUPABASE OPERATIONS
# ============================================

def _get_supabase():
    """Create and return a Supabase client."""
    if not SUPABASE_URL or not SUPABASE_SERVICE_KEY:
        print(
            "ERROR: AGENCY_RESOURCES_SUPABASE_URL and AGENCY_RESOURCES_SERVICE_KEY "
            "must be set in the environment.",
            flush=True,
        )
        sys.exit(1)

    try:
        from supabase import create_client
    except ImportError:
        print("ERROR: supabase package not installed. Run: pip install supabase", flush=True)
        sys.exit(1)

    return create_client(SUPABASE_URL, SUPABASE_SERVICE_KEY)


def _upsert_client(supabase, company_name: str, website: Optional[str]) -> str:
    """
    Upsert a record into the `clients` table (see /schema.sql). Uses `slug` as
    the conflict key so callers can re-submit the same form without creating
    duplicate client rows. Returns the client UUID.
    """
    slug = _slugify(company_name)

    record = {
        "company_name": company_name,
        "slug": slug,
    }
    if website:
        record["website"] = website

    print(f"  Upserting client: company_name={company_name!r}, slug={slug!r}", flush=True)

    try:
        result = supabase.table("clients").upsert(
            record, on_conflict="slug"
        ).execute()

        if result.data:
            client_id = result.data[0]["id"]
            print(f"  Client upserted -> id={client_id}", flush=True)
            return client_id
        raise RuntimeError(f"Upsert returned no data: {result}")
    except Exception as e:
        err_msg = str(e)
        # Fallback path if no unique constraint exists on slug yet
        if "no unique or exclusion constraint" in err_msg:
            print("  No unique constraint on 'slug' — falling back to select-or-insert", flush=True)
            return _select_or_insert_client(supabase, company_name, slug, website)
        raise


def _select_or_insert_client(
    supabase,
    company_name: str,
    slug: str,
    website: Optional[str],
) -> str:
    """Fallback: try to find existing client by slug, or insert new one."""
    existing = supabase.table("clients").select("id").eq("slug", slug).limit(1).execute()
    if existing.data:
        client_id = existing.data[0]["id"]
        if website:
            supabase.table("clients").update({"website": website}).eq("id", client_id).execute()
        print(f"  Found existing client -> id={client_id}", flush=True)
        return client_id

    record = {
        "company_name": company_name,
        "slug": slug,
        "website": website,
    }
    record = {k: v for k, v in record.items() if v is not None}

    result = supabase.table("clients").insert(record).execute()
    if result.data:
        client_id = result.data[0]["id"]
        print(f"  Inserted new client -> id={client_id}", flush=True)
        return client_id

    raise RuntimeError(f"Failed to insert client: {result}")


def _insert_onboarding(supabase, onboarding_data: Dict) -> str:
    """
    Insert a record into the `client_onboarding` table.
    Returns the onboarding record UUID.
    """
    print("  Inserting client_onboarding record...", flush=True)

    result = supabase.table("client_onboarding").insert(onboarding_data).execute()

    if result.data:
        onboarding_id = result.data[0]["id"]
        print(f"  Onboarding record created -> id={onboarding_id}", flush=True)
        return onboarding_id

    raise RuntimeError(f"Failed to insert onboarding record: {result}")


# ============================================
# CORE PROCESSING
# ============================================

def process_submission(payload: Dict) -> Dict[str, Any]:
    """
    Process a Tally form submission payload and write to Supabase.

    This is the main entry point — importable by serverless handlers, edge
    workers, or the CLI modes below.

    Args:
        payload: The full Tally webhook payload dict (with eventType, data, etc.)
                 OR just the inner data dict (with responseId, fields, etc.)

    Returns:
        Dict with processing results:
          - success: bool
          - client_id: str (UUID)
          - onboarding_id: str (UUID)
          - company_name: str
          - message: str
    """
    print("=" * 60, flush=True)
    print("TALLY ONBOARDING FORM PROCESSOR", flush=True)
    print(f"Started: {datetime.now(timezone.utc).isoformat()}", flush=True)
    print("=" * 60, flush=True)

    # ---- 1. Normalize payload structure ----
    # Accept either the full webhook envelope or just the data object
    if "data" in payload and "fields" in payload.get("data", {}):
        event_type = payload.get("eventType")
        data = payload["data"]
        print(f"  Event type: {event_type}", flush=True)
    elif "fields" in payload:
        data = payload
        print("  Received bare data object (no event wrapper)", flush=True)
    else:
        return {
            "success": False,
            "message": "Invalid payload: no 'fields' found in payload or payload.data",
        }

    response_id = data.get("responseId") or data.get("submissionId") or "unknown"
    form_id = data.get("formId", TALLY_FORM_ID)
    form_name = data.get("formName", "")
    submitted_at = data.get("createdAt") or datetime.now(timezone.utc).isoformat()

    fields_list = data.get("fields", [])
    print(f"  Response ID: {response_id}", flush=True)
    print(f"  Form: {form_name} ({form_id})", flush=True)
    print(f"  Fields received: {len(fields_list)}", flush=True)

    # ---- 2. Parse fields into a lookup dict ----
    fields_dict = _fields_to_dict(fields_list)

    # ---- 3. Extract key values ----
    website = _stringify(_get_field_value(
        fields_dict, "website url", "website", "company website",
    ))
    domain = _extract_domain(website) if website else None

    contact_name = _stringify(_get_field_value(
        fields_dict, "primary contact name", "contact name", "your name",
    ))
    contact_email = _stringify(_get_field_value(
        fields_dict, "primary contact email", "contact email", "email",
    ))
    contact_phone = _stringify(_get_field_value(
        fields_dict, "primary contact phone", "contact phone", "phone", "phone number",
    ))

    company_name = _derive_company_name(fields_dict, domain)

    target_industries = _stringify(_get_field_value(
        fields_dict, "target industries", "industries",
        "what industries do you target?",
    ))
    target_titles = _stringify(_get_field_value(
        fields_dict, "target titles", "titles",
        "what titles do you target?", "decision-maker titles",
    ))

    scheduling_link = _stringify(_get_field_value(
        fields_dict, "scheduling link", "calendar link", "booking link",
        "cal.com link", "calendly link",
    ))
    tone = _stringify(_get_field_value(
        fields_dict, "preferred tone", "tone",
        "what tone do you prefer?", "tone of voice",
    ))
    reply_handling = _stringify(_get_field_value(
        fields_dict, "reply handling", "how should we handle replies?",
    ))
    sending_persona = _stringify(_get_field_value(
        fields_dict, "sending persona", "persona",
        "who should emails come from?",
    ))

    # Captured as text (schema column is `existing_database_details`). If the
    # form field is a Yes/No boolean we stringify it; if it's free text we pass
    # through unchanged.
    existing_db_raw = _get_field_value(
        fields_dict,
        "have an existing lead/prospect database?",
        "existing database",
        "do you have an existing database?",
        "existing lead database",
    )
    existing_database_details = _stringify(existing_db_raw)

    print("\n  Extracted values:", flush=True)
    print(f"    Company name:  {company_name}", flush=True)
    print(f"    Website:       {website}", flush=True)
    print(f"    Domain:        {domain}", flush=True)
    print(f"    Contact:       {contact_name} <{contact_email}>", flush=True)
    print(f"    Contact phone: {contact_phone}", flush=True)
    print(f"    Existing DB:   {existing_database_details}", flush=True)

    # ---- 4. Connect to Supabase ----
    supabase = _get_supabase()

    # ---- 5. Upsert into clients table ----
    client_display_name = company_name or contact_name or domain or "Unknown Client"
    print(f"\n  Step 1: Upsert client — {client_display_name!r}", flush=True)
    client_id = _upsert_client(supabase, client_display_name, website)

    # ---- 6. Build and insert client_onboarding record ----
    print("\n  Step 2: Insert onboarding record", flush=True)
    onboarding_record = {
        "client_id": client_id,
        "status": "pending",
        "contact_name": contact_name,
        "contact_email": contact_email,
        "contact_phone": contact_phone,
        "target_industries": target_industries,
        "target_titles": target_titles,
        "scheduling_link": scheduling_link,
        "tone": tone,
        "reply_handling": reply_handling,
        "sending_persona": sending_persona,
        "existing_database_details": existing_database_details,
        "form_data": {
            "tally_response_id": response_id,
            "tally_form_id": form_id,
            "tally_form_name": form_name,
            "submitted_at": submitted_at,
            "fields": fields_list,
        },
        "submitted_at": submitted_at,
    }

    # Remove None values so Supabase uses column defaults
    onboarding_record = {k: v for k, v in onboarding_record.items() if v is not None}

    onboarding_id = _insert_onboarding(supabase, onboarding_record)

    # ---- 7. Summary ----
    print(f"\n{'=' * 60}", flush=True)
    print("PROCESSING COMPLETE", flush=True)
    print(f"{'=' * 60}", flush=True)
    print(f"  Client:     {client_display_name} (id={client_id})", flush=True)
    print(f"  Onboarding: id={onboarding_id}, status=pending", flush=True)
    print(f"  Response:   {response_id}", flush=True)
    print(f"  Fields:     {len(fields_list)} stored in form_data", flush=True)

    return {
        "success": True,
        "client_id": client_id,
        "onboarding_id": onboarding_id,
        "company_name": client_display_name,
        "tally_response_id": response_id,
        "message": f"Onboarding submitted for {client_display_name}. Status: pending.",
    }


# ============================================
# TALLY API — Manual fetch mode
# ============================================

def _tally_headers() -> Dict[str, str]:
    """Return authorization headers for the Tally API."""
    if not TALLY_API_KEY:
        print("ERROR: TALLY_API_KEY env var is required for --fetch-latest / --submission-id.", flush=True)
        sys.exit(1)
    return {
        "Authorization": f"Bearer {TALLY_API_KEY}",
        "Accept": "application/json",
    }


def fetch_submission_by_id(submission_id: str) -> Optional[Dict]:
    """
    Fetch a specific submission from Tally by its response/submission ID.
    Returns the submission data dict wrapped as a webhook payload, or None.
    """
    import requests

    if not TALLY_FORM_ID:
        print("ERROR: TALLY_FORM_ID env var is required for --submission-id.", flush=True)
        return None

    print(f"Fetching submission {submission_id} from Tally API...", flush=True)

    url = f"{TALLY_API_BASE}/forms/{TALLY_FORM_ID}/submissions"
    resp = requests.get(url, headers=_tally_headers())

    if resp.status_code != 200:
        print(f"  ERROR: Tally API returned {resp.status_code}: {resp.text[:300]}", flush=True)
        return None

    data = resp.json()
    submissions = data.get("data", data.get("submissions", []))

    # Paginated responses may nest submissions inside 'data'
    if isinstance(submissions, dict):
        submissions = submissions.get("submissions", [])

    for sub in submissions:
        sid = sub.get("responseId") or sub.get("submissionId") or sub.get("id")
        if sid == submission_id:
            print(f"  Found submission {submission_id}", flush=True)
            return _wrap_as_webhook_payload(sub)

    print(f"  Submission {submission_id} not found in {len(submissions)} results", flush=True)
    return None


def fetch_latest_submission() -> Optional[Dict]:
    """
    Fetch the most recent submission from the Tally form.
    Returns the submission data dict wrapped as a webhook payload, or None.
    """
    import requests

    if not TALLY_FORM_ID:
        print("ERROR: TALLY_FORM_ID env var is required for --fetch-latest.", flush=True)
        return None

    print(f"Fetching latest submission from form {TALLY_FORM_ID}...", flush=True)

    url = f"{TALLY_API_BASE}/forms/{TALLY_FORM_ID}/submissions"
    resp = requests.get(url, headers=_tally_headers())

    if resp.status_code != 200:
        print(f"  ERROR: Tally API returned {resp.status_code}: {resp.text[:300]}", flush=True)
        return None

    data = resp.json()
    submissions = data.get("data", data.get("submissions", []))

    if isinstance(submissions, dict):
        submissions = submissions.get("submissions", [])

    if not submissions:
        print("  No submissions found", flush=True)
        return None

    # Tally returns newest first by default
    latest = submissions[0]
    sid = latest.get("responseId") or latest.get("submissionId") or latest.get("id", "unknown")
    print(f"  Latest submission: {sid}", flush=True)

    return _wrap_as_webhook_payload(latest)


def _wrap_as_webhook_payload(submission: Dict) -> Dict:
    """
    Wrap a raw Tally API submission response into the webhook payload format
    that process_submission() expects.
    """
    # Already a webhook payload
    if "eventType" in submission and "data" in submission:
        return submission

    # Top-level fields -> wrap in standard envelope
    if "fields" in submission:
        return {
            "eventType": "FORM_RESPONSE",
            "createdAt": submission.get("createdAt", datetime.now(timezone.utc).isoformat()),
            "data": submission,
        }

    # Some Tally API responses use 'questions'/'answers' instead of 'fields'
    if "questions" in submission or "answers" in submission:
        fields = []
        answers = submission.get("answers", submission.get("questions", []))
        if isinstance(answers, list):
            for ans in answers:
                fields.append({
                    "key": ans.get("key", ans.get("questionId", "")),
                    "label": ans.get("label", ans.get("question", "")),
                    "type": ans.get("type", "UNKNOWN"),
                    "value": ans.get("value", ans.get("answer", "")),
                })
        return {
            "eventType": "FORM_RESPONSE",
            "createdAt": submission.get("createdAt", datetime.now(timezone.utc).isoformat()),
            "data": {
                "responseId": submission.get("responseId") or submission.get("submissionId") or submission.get("id"),
                "formId": TALLY_FORM_ID,
                "formName": submission.get("formName", "Client Onboarding"),
                "createdAt": submission.get("createdAt"),
                "fields": fields,
            },
        }

    # Last resort — return as-is wrapped
    return {
        "eventType": "FORM_RESPONSE",
        "createdAt": submission.get("createdAt", datetime.now(timezone.utc).isoformat()),
        "data": submission,
    }


# ============================================
# CLI ENTRY POINT
# ============================================

def main():
    parser = argparse.ArgumentParser(
        description="Process Tally onboarding form submissions and write to Supabase.",
    )
    parser.add_argument(
        "--file", "-f",
        type=str,
        help="Path to a JSON file containing the Tally webhook payload",
    )
    parser.add_argument(
        "--fetch-latest",
        action="store_true",
        help="Fetch the latest submission from Tally API and process it",
    )
    parser.add_argument(
        "--submission-id", "-s",
        type=str,
        help="Fetch a specific submission by ID from Tally API and process it",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Parse and display extracted data without writing to Supabase",
    )

    args = parser.parse_args()

    payload = None

    # Mode 1: File input
    if args.file:
        print(f"Reading payload from file: {args.file}", flush=True)
        try:
            with open(args.file, "r") as f:
                payload = json.load(f)
        except Exception as e:
            print(f"ERROR: Failed to read file {args.file}: {e}", flush=True)
            return 1

    # Mode 2: Fetch latest from Tally API
    elif args.fetch_latest:
        payload = fetch_latest_submission()
        if not payload:
            print("ERROR: Could not fetch latest submission", flush=True)
            return 1

    # Mode 3: Fetch specific submission from Tally API
    elif args.submission_id:
        payload = fetch_submission_by_id(args.submission_id)
        if not payload:
            print(f"ERROR: Could not fetch submission {args.submission_id}", flush=True)
            return 1

    # Mode 4: stdin (webhook mode)
    else:
        if not sys.stdin.isatty():
            print("Reading payload from stdin...", flush=True)
            try:
                raw = sys.stdin.read()
                payload = json.loads(raw)
            except json.JSONDecodeError as e:
                print(f"ERROR: Invalid JSON on stdin: {e}", flush=True)
                return 1
        else:
            parser.print_help()
            print("\nNo input provided. Use --file, --fetch-latest, --submission-id, or pipe JSON to stdin.", flush=True)
            return 1

    # Dry-run: parse + display only, no Supabase writes
    if args.dry_run:
        print("\n=== DRY RUN — No Supabase writes ===\n", flush=True)

        if "data" in payload and "fields" in payload.get("data", {}):
            data = payload["data"]
        elif "fields" in payload:
            data = payload
        else:
            print("ERROR: No fields found in payload", flush=True)
            return 1

        fields_dict = _fields_to_dict(data.get("fields", []))

        print(f"Response ID: {data.get('responseId', 'N/A')}", flush=True)
        print(f"Form ID:     {data.get('formId', 'N/A')}", flush=True)
        print(f"Fields:      {len(data.get('fields', []))}", flush=True)

        website = _stringify(_get_field_value(fields_dict, "website url", "website", "company website"))
        domain = _extract_domain(website) if website else None
        company_name = _derive_company_name(fields_dict, domain)

        print("\nExtracted:", flush=True)
        print(f"  Company:    {company_name}", flush=True)
        print(f"  Website:    {website}", flush=True)
        print(f"  Domain:     {domain}", flush=True)
        print(f"  Contact:    {_stringify(_get_field_value(fields_dict, 'primary contact name', 'contact name', 'your name'))}", flush=True)
        print(f"  Email:      {_stringify(_get_field_value(fields_dict, 'primary contact email', 'contact email', 'email'))}", flush=True)
        print(f"  Phone:      {_stringify(_get_field_value(fields_dict, 'primary contact phone', 'contact phone', 'phone'))}", flush=True)
        print(f"  Industries: {_stringify(_get_field_value(fields_dict, 'target industries', 'industries'))}", flush=True)
        print(f"  Titles:     {_stringify(_get_field_value(fields_dict, 'target titles', 'titles'))}", flush=True)
        print(f"  Tone:       {_stringify(_get_field_value(fields_dict, 'preferred tone', 'tone'))}", flush=True)
        print(f"  Database:   {_stringify(_get_field_value(fields_dict, 'have an existing lead/prospect database?', 'existing database'))}", flush=True)

        print("\nAll field labels:", flush=True)
        for label in sorted(fields_dict.keys()):
            val = fields_dict[label]
            display = str(val)[:80] + "..." if len(str(val)) > 80 else str(val)
            print(f"  [{label}] = {display}", flush=True)

        print("\n=== DRY RUN COMPLETE ===", flush=True)
        return 0

    # Process the submission
    try:
        result = process_submission(payload)

        if result.get("success"):
            print(f"\nResult: {json.dumps(result, indent=2)}", flush=True)
            return 0
        print(f"\nFailed: {result.get('message', 'Unknown error')}", flush=True)
        return 1

    except Exception as e:
        print(f"\nERROR: {e}", flush=True)
        import traceback
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    sys.exit(main())
