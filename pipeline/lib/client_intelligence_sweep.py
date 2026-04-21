#!/usr/bin/env python3
"""
Client Intelligence Sweep — 6 parallel research agents build a comprehensive
intelligence profile for a new client.

Agents:
  1. LinkedIn scrape (sending persona / company page)
  2. Website audit (services, pricing, trust signals, tech stack)
  3. Social proof scan (reviews, press, awards, case studies)
  4. News / signal detection (last 6 months)
  5. Competitor analysis (positioning, pricing, cold email angles)
  6. Database assessment (existing list potential, reactivation)

Usage:
  python3 pipeline/lib/client_intelligence_sweep.py --client-id <uuid>
  python3 pipeline/lib/client_intelligence_sweep.py --client-id <uuid> --dry-run

Cost: ~$0.50-1.00 per run (research APIs + Sonnet synthesis)

NOTE ON EXTERNAL RESEARCH CONNECTORS:
  The 6 agents below reference optional helpers (browser automation, a meta
  search client, a neural-search research client, a news-search client).
  None ship with the blueprint — each call is wrapped in try/except so
  missing dependencies cause that agent to return status="failed" instead of
  crashing the whole sweep. Plug in your own scraping/research adapter under
  a matching module path, or replace the calls entirely.
"""

import argparse
import asyncio
import json
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from pipeline._helpers import (
    load_client_context,
    call_sonnet_json,
    update_onboarding_field,
    load_env,
)

load_env()


# ---------------------------------------------------------------------------
# Form data helpers
# ---------------------------------------------------------------------------

def _extract_form_value(form_data, label_needle, default=None):
    """Pull a value from form_data whether it's a flat dict or list of
    {label, value} objects.  label_needle is case-insensitive."""
    if form_data is None:
        return default
    if isinstance(form_data, dict):
        # flat dict — try exact key first, then case-insensitive scan
        if label_needle in form_data:
            return form_data[label_needle]
        lower = label_needle.lower()
        for k, v in form_data.items():
            if lower in k.lower():
                return v
        return default
    if isinstance(form_data, list):
        lower = label_needle.lower()
        for item in form_data:
            label = (item.get("label") or item.get("key") or "").lower()
            if lower in label:
                return item.get("value", default)
    return default


def _get_domain(ctx):
    """Best-effort domain from client data."""
    c = ctx.get("client") or {}
    ob = ctx.get("onboarding") or {}
    fd = ctx.get("form_data")
    return (
        ob.get("website_url")
        or c.get("domain")
        or _extract_form_value(fd, "website")
        or _extract_form_value(fd, "domain")
    )


def _get_company_name(ctx):
    return ctx.get("company_name") or (ctx.get("client") or {}).get("name") or "Unknown"


# ---------------------------------------------------------------------------
# Agent 1: LinkedIn scrape
# ---------------------------------------------------------------------------

def linkedin_scrape(ctx):
    ob = ctx.get("onboarding") or {}
    fd = ctx.get("form_data")
    linkedin_url = (
        ob.get("sending_persona")
        or _extract_form_value(fd, "linkedin")
        or _extract_form_value(fd, "sending_persona")
    )
    company = _get_company_name(ctx)

    result = {
        "status": "failed",
        "followers": None,
        "headline": None,
        "recent_posts": [],
        "engagement_notes": None,
        "error": None,
    }

    # --- Try browser automation first ---
    if linkedin_url:
        try:
            from pipeline.scrapers.browser_automation import navigate_and_capture  # type: ignore
            cap = asyncio.run(navigate_and_capture(linkedin_url))
            if cap.get("success"):
                result["status"] = "ok"
                result["headline"] = cap.get("title")
                return result
        except Exception:
            pass  # fall through to next adapter

    # --- Fallback: meta search for the LinkedIn page ---
    if not linkedin_url:
        try:
            from pipeline.scrapers.meta_search import search as meta_search, ensure_server_running  # type: ignore
            ensure_server_running()
            sr = meta_search(f"site:linkedin.com/company {company}", num_results=3)
            for item in sr.get("organic", []):
                if "linkedin.com" in item.get("link", ""):
                    linkedin_url = item["link"]
                    break
        except Exception:
            pass

    # --- Fallback: neural-research search ---
    try:
        from pipeline.scrapers.neural_research import search as neural_search  # type: ignore
        query = f"site:linkedin.com {company}" if not linkedin_url else linkedin_url
        px = neural_search(query, domains=["linkedin.com"])
        content = px.get("content", "")
        if content:
            result["status"] = "ok"
            result["headline"] = content[:300]
            result["engagement_notes"] = content
            return result
    except Exception as e:
        result["error"] = str(e)

    return result


# ---------------------------------------------------------------------------
# Agent 2: Website audit
# ---------------------------------------------------------------------------

def website_audit(ctx):
    domain = _get_domain(ctx)

    result = {
        "status": "failed",
        "services": [],
        "pricing_signals": [],
        "trust_signals": [],
        "tech_stack": [],
        "key_messaging": [],
        "error": None,
    }

    if not domain:
        result["error"] = "No website URL or domain found in client data"
        return result

    url = domain if domain.startswith("http") else f"https://{domain}"

    # --- Browser automation: extract page text ---
    try:
        from pipeline.scrapers.browser_automation import run_automation  # type: ignore
        cap = asyncio.run(run_automation(
            url=url,
            actions=[
                {"type": "wait", "navigation": True, "state": "networkidle"},
                {"type": "extract", "selector": "body", "name": "body_text"},
            ],
            headless=True,
        ))
        if cap.get("success") and cap.get("data", {}).get("body_text"):
            result["key_messaging"] = [cap["data"]["body_text"][:2000]]
    except Exception:
        pass

    # --- Neural deep research ---
    try:
        from pipeline.scrapers.neural_research import research  # type: ignore
        px = research(
            f"What does {domain} offer? Pricing, services, trust signals, tech stack",
            focus_areas=["services offered", "pricing model", "trust signals", "technology stack"],
        )
        content = px.get("content", "")
        if content:
            result["status"] = "ok"
            # Store the full research; synthesis will parse it
            result["research_content"] = content
            result["citations"] = px.get("citations", [])
            return result
    except Exception as e:
        result["error"] = str(e)

    # If browser got something, still mark ok
    if result["key_messaging"]:
        result["status"] = "ok"

    return result


# ---------------------------------------------------------------------------
# Agent 3: Social proof scan
# ---------------------------------------------------------------------------

def social_proof_scan(ctx):
    company = _get_company_name(ctx)
    fd = ctx.get("form_data")
    brand_names = _extract_form_value(fd, "brand") or ""

    search_term = company
    if brand_names and brand_names != company:
        search_term = f"{company} {brand_names}"

    result = {
        "status": "failed",
        "reviews": [],
        "press_mentions": [],
        "awards": [],
        "case_studies": [],
        "overall_credibility": "unknown",
        "error": None,
    }

    # --- Meta search ---
    try:
        from pipeline.scrapers.meta_search import search as meta_search, ensure_server_running  # type: ignore
        ensure_server_running()
        sr = meta_search(
            f"{search_term} reviews testimonials case studies awards press",
            num_results=15,
        )
        for item in sr.get("organic", []):
            snippet = item.get("snippet", "")
            link = item.get("link", "")
            title = item.get("title", "")
            lower = (title + " " + snippet).lower()
            if any(w in lower for w in ["review", "testimonial", "rating"]):
                result["reviews"].append({"source": link, "summary": snippet[:200]})
            elif any(w in lower for w in ["press", "news", "announce", "feature"]):
                result["press_mentions"].append(f"{title} — {link}")
            elif any(w in lower for w in ["award", "winner", "recognized"]):
                result["awards"].append(f"{title} — {link}")
            elif any(w in lower for w in ["case study", "success story", "client result"]):
                result["case_studies"].append(f"{title} — {link}")
    except Exception:
        pass

    # --- Neural research ---
    try:
        from pipeline.scrapers.neural_research import search as neural_search  # type: ignore
        px = neural_search(f"{search_term} reviews testimonials case studies awards")
        content = px.get("content", "")
        if content:
            result["status"] = "ok"
            result["neural_content"] = content
            result["citations"] = px.get("citations", [])
    except Exception as e:
        result["error"] = str(e)

    # Credibility heuristic
    total = len(result["reviews"]) + len(result["press_mentions"]) + len(result["awards"]) + len(result["case_studies"])
    if total >= 8:
        result["overall_credibility"] = "strong"
    elif total >= 3:
        result["overall_credibility"] = "moderate"
    elif total >= 1:
        result["overall_credibility"] = "weak"

    if result["reviews"] or result["press_mentions"] or result["awards"] or result["case_studies"]:
        result["status"] = "ok"

    return result


# ---------------------------------------------------------------------------
# Agent 4: News / signals
# ---------------------------------------------------------------------------

def news_signals(ctx):
    company = _get_company_name(ctx)
    six_months_ago = (datetime.now(tz=timezone.utc) - timedelta(days=180)).strftime("%Y-%m-%d")

    result = {
        "status": "failed",
        "signals": [],
        "signal_strength": "none",
        "error": None,
    }

    try:
        from pipeline.scrapers.news_search import run_search  # type: ignore
        hits = run_search(
            query=company,
            category="news",
            limit=15,
            start_date=six_months_ago,
        )

        for h in (hits or []):
            signal_type = "other"
            title = (h.get("company") or h.get("highlight") or "")
            desc = h.get("description", "")
            combined = (title + " " + desc).lower()
            if any(w in combined for w in ["fund", "raised", "series", "invest"]):
                signal_type = "funding"
            elif any(w in combined for w in ["partner", "collaboration", "alliance"]):
                signal_type = "partnership"
            elif any(w in combined for w in ["hiring", "job", "recruit", "open role"]):
                signal_type = "hiring"
            elif any(w in combined for w in ["launch", "release", "announce", "new product"]):
                signal_type = "product_launch"

            result["signals"].append({
                "type": signal_type,
                "title": h.get("company", ""),
                "date": h.get("published_date", ""),
                "source": h.get("source_url") or h.get("website", ""),
                "summary": desc[:300],
            })

        count = len(result["signals"])
        if count >= 8:
            result["signal_strength"] = "strong"
        elif count >= 3:
            result["signal_strength"] = "moderate"
        elif count >= 1:
            result["signal_strength"] = "weak"

        result["status"] = "ok"
    except Exception as e:
        result["error"] = str(e)

    return result


# ---------------------------------------------------------------------------
# Agent 5: Competitor analysis
# ---------------------------------------------------------------------------

def competitor_analysis(ctx):
    company = _get_company_name(ctx)
    fd = ctx.get("form_data")
    ob = ctx.get("onboarding") or {}
    c = ctx.get("client") or {}

    competitors_raw = (
        _extract_form_value(fd, "competitor")
        or _extract_form_value(fd, "competitors")
        or ob.get("competitors")
        or ""
    )
    industry = (
        _extract_form_value(fd, "industry")
        or _extract_form_value(fd, "vertical")
        or ob.get("target_industries")
        or c.get("industry")
        or "their industry"
    )

    result = {
        "status": "failed",
        "competitors": [],
        "market_saturation": "medium",
        "differentiation_angles": [],
        "error": None,
    }

    query = f"Compare {company} vs competitors in {industry}. Positioning, pricing, messaging, cold email angles."
    if competitors_raw:
        query = f"Compare {company} vs {competitors_raw} in {industry}. Positioning, pricing, messaging, cold email angles."

    try:
        from pipeline.scrapers.neural_research import research  # type: ignore
        px = research(
            query,
            focus_areas=["competitive positioning", "pricing", "messaging"],
        )
        content = px.get("content", "")
        if content:
            result["status"] = "ok"
            result["research_content"] = content
            result["citations"] = px.get("citations", [])
    except Exception as e:
        result["error"] = str(e)

    return result


# ---------------------------------------------------------------------------
# Agent 6: Database assessment (pure logic, no API calls)
# ---------------------------------------------------------------------------

def database_assessment(ctx):
    fd = ctx.get("form_data")
    ob = ctx.get("onboarding") or {}

    has_db = (
        _extract_form_value(fd, "existing_database")
        or _extract_form_value(fd, "has_existing_database")
        or _extract_form_value(fd, "database")
        or _extract_form_value(fd, "contact list")
        or ob.get("has_existing_database")
    )
    db_size = (
        _extract_form_value(fd, "database_size")
        or _extract_form_value(fd, "list_size")
        or _extract_form_value(fd, "contacts")
    )
    db_recency = (
        _extract_form_value(fd, "recency")
        or _extract_form_value(fd, "last_updated")
        or _extract_form_value(fd, "how recent")
    )

    # Normalize boolean-ish values
    has_db_bool = None
    if has_db is not None:
        has_db_str = str(has_db).lower().strip()
        has_db_bool = has_db_str in ("yes", "true", "1", "y")

    estimated_size = None
    if db_size:
        try:
            estimated_size = int(str(db_size).replace(",", "").replace("+", "").strip())
        except ValueError:
            # Try to extract a number
            import re
            nums = re.findall(r"\d+", str(db_size))
            if nums:
                estimated_size = int(nums[0])

    recency = "unknown"
    if db_recency:
        r = str(db_recency).lower()
        if any(w in r for w in ["recent", "this year", "2026", "2025", "month", "week", "current"]):
            recency = "recent"
        elif any(w in r for w in ["old", "stale", "2023", "2022", "year", "outdated"]):
            recency = "stale"

    # Potential assessment
    if has_db_bool is False or (has_db_bool is None and estimated_size is None):
        potential = "none"
        recommendation = "No existing database. Start fresh with TAM building and enrichment."
        reactivation = False
    elif estimated_size and estimated_size >= 5000 and recency == "recent":
        potential = "high"
        recommendation = f"Strong existing list (~{estimated_size:,} contacts, {recency}). Run dedup, verify emails, then launch reactivation sequence before new outbound."
        reactivation = True
    elif estimated_size and estimated_size >= 1000:
        potential = "medium"
        recommendation = f"Decent list (~{estimated_size:,} contacts). Verify, clean, and enrich before use. Supplement with fresh TAM pull."
        reactivation = recency != "stale"
    elif has_db_bool:
        potential = "low"
        recommendation = "Has a database but size/quality unclear. Audit it before deciding on reactivation vs fresh build."
        reactivation = False
    else:
        potential = "none"
        recommendation = "No database information provided. Assume fresh build needed."
        reactivation = False

    return {
        "status": "ok",
        "potential": potential,
        "estimated_size": estimated_size,
        "recency": recency,
        "has_emails": has_db_bool,
        "recommendation": recommendation,
        "reactivation_sequence_needed": reactivation,
    }


# ---------------------------------------------------------------------------
# Synthesis
# ---------------------------------------------------------------------------

def synthesize_intelligence(results, ctx):
    company = _get_company_name(ctx)
    system = (
        "You are an expert B2B sales intelligence analyst. "
        "Given raw research data from 6 parallel agents, synthesize a clean intelligence profile. "
        "Be specific and actionable. Focus on what matters for cold email outreach and lead generation."
    )
    user = f"""Company: {company}

Here are the raw results from 6 research agents. Synthesize them into a clean intelligence profile.

RAW AGENT RESULTS:
{json.dumps(results, indent=2, default=str)}

Return a JSON object with this exact schema:
{{
  "assets": {{
    "social_proof": ["list of notable proof points — reviews, testimonials, media mentions"],
    "brand_names": ["any brand names, product names, or sub-brands discovered"],
    "case_studies": ["notable case studies or client success stories"],
    "linkedin_followers": 0
  }},
  "unfair_advantages": ["things this company has that competitors don't — be specific"],
  "risks": ["anything concerning — weak online presence, bad reviews, red flags"],
  "competitor_landscape": {{
    "competitors": [
      {{"name": "str", "positioning": "str", "pricing": "str", "cold_email_angle": "str"}}
    ],
    "market_saturation": "high|medium|low",
    "differentiation_angles": ["angles we can use in outreach to differentiate this client"]
  }},
  "database_reactivation": {{
    "potential": "high|medium|low|none",
    "size": 0,
    "recommendation": "str"
  }},
  "signal_strength": "strong|moderate|weak|none",
  "key_signals": ["list the most important recent signals/news"],
  "website_analysis": {{
    "services": ["list of services offered"],
    "pricing_signals": ["any pricing info discovered"],
    "trust_signals": ["trust badges, certifications, notable clients"],
    "tech_stack": ["technologies used"]
  }}
}}"""

    intelligence = call_sonnet_json(system, user, max_tokens=4096)
    intelligence["raw_results"] = results
    return intelligence


# ---------------------------------------------------------------------------
# Orchestration
# ---------------------------------------------------------------------------

def run_sweep(client_id, dry_run=False):
    ctx = load_client_context(client_id)
    company = _get_company_name(ctx)
    print(f"\n{'='*60}")
    print(f"  Intelligence Sweep: {company}")
    print(f"  Client ID: {client_id}")
    print(f"  Mode: {'DRY RUN' if dry_run else 'LIVE'}")
    print(f"{'='*60}\n")

    agents = {
        "linkedin": linkedin_scrape,
        "website": website_audit,
        "social_proof": social_proof_scan,
        "news_signals": news_signals,
        "competitors": competitor_analysis,
        "database": database_assessment,
    }

    results = {}
    with ThreadPoolExecutor(max_workers=3) as executor:
        futures = {executor.submit(fn, ctx): name for name, fn in agents.items()}
        for future in as_completed(futures):
            name = futures[future]
            try:
                results[name] = future.result()
                status = results[name].get("status", "unknown")
                print(f"  [{name}] {status}")
            except Exception as e:
                results[name] = {"status": "failed", "error": str(e)}
                print(f"  [{name}] FAILED: {e}")

    # Synthesize
    print("\n  Synthesizing intelligence profile...")
    intelligence = synthesize_intelligence(results, ctx)

    if not dry_run:
        update_onboarding_field(client_id, "intelligence_data", intelligence)
        print("  Saved to client_onboarding.intelligence_data")

    # Summary
    succeeded = sum(1 for r in results.values() if r.get("status") == "ok")
    failed = len(results) - succeeded
    print(f"\n{'='*60}")
    print(f"  Results: {succeeded}/6 agents succeeded, {failed} failed")
    signal = intelligence.get("signal_strength", "unknown")
    print(f"  Signal strength: {signal}")
    db_pot = intelligence.get("database_reactivation", {}).get("potential", "unknown")
    print(f"  Database potential: {db_pot}")
    risks = intelligence.get("risks", [])
    if risks:
        print(f"  Risks: {len(risks)} identified")
    print(f"{'='*60}\n")

    return intelligence


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(
        description="Run 6 parallel research agents to build a client intelligence profile",
    )
    parser.add_argument("--client-id", required=True, help="Client UUID")
    parser.add_argument("--dry-run", action="store_true", help="Run without writing to DB")
    args = parser.parse_args()

    result = run_sweep(args.client_id, dry_run=args.dry_run)

    if args.dry_run:
        print(json.dumps(result, indent=2, default=str))


if __name__ == "__main__":
    main()
