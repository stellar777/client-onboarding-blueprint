"""Default notifications adapter — Discord webhooks.

Exposes two functions the orchestrator depends on:

    notify(message, title, fields=None, color=BRAND_COLOR)
        Fire-and-forget embed post to DISCORD_WEBHOOK_URL.

    pipeline_summary(ctx, client_id, errors=None)
        Rich completion summary with offers, signals, contact, status.

To swap channels (Slack, email, SMS, etc.), replace this file with a module
that exposes the same two function signatures. The orchestrator does not
care how the message is delivered.

Environment:
    DISCORD_WEBHOOK_URL             - Required. If unset, calls are no-ops.
    DISCORD_ALERTS_WEBHOOK_URL      - Optional. Preferred over DISCORD_WEBHOOK_URL
                                      when set (useful for routing alerts to a
                                      separate channel).
"""
from __future__ import annotations

import json
import os
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pipeline._helpers import load_env


# Default embed color. Override by passing `color=` to notify(). Discord blurple.
BRAND_COLOR = 0x5865F2

# Status colors used by pipeline_summary()
COLOR_OK = 0x22C55E       # green
COLOR_WARN = 0xF59E0B     # amber
COLOR_ERROR = 0xEF4444    # red


def notify(
    message: str,
    title: str = "Onboarding Pipeline",
    fields: list | None = None,
    color: int = BRAND_COLOR,
) -> None:
    """Send a Discord embed. fields = [{"name": "...", "value": "...", "inline": bool}].

    Fire-and-forget — swallows all errors so a failed ping never blocks the pipeline.
    """
    try:
        load_env()
        url = os.environ.get("DISCORD_ALERTS_WEBHOOK_URL") or os.environ.get("DISCORD_WEBHOOK_URL")
        if not url:
            return
        embed: dict = {"title": title, "description": message, "color": color}
        if fields:
            embed["fields"] = fields
        payload = json.dumps({"embeds": [embed]}).encode()
        req = urllib.request.Request(
            url,
            data=payload,
            headers={
                "Content-Type": "application/json",
                "User-Agent": "OnboardingBlueprint/1.0",
            },
        )
        urllib.request.urlopen(req, timeout=5)
    except Exception:
        pass


def pipeline_summary(ctx: dict, client_id: str, errors: list | None = None) -> None:
    """Send a rich pipeline completion summary.

    Args:
        ctx: The client context dict from load_client_context()
        client_id: The client UUID (unused in output, kept for adapter parity)
        errors: Optional list of (step_name, error_message) tuples
    """
    company = ctx.get("company_name", "Unknown")

    offers = ctx.get("offers", []) or []
    top_offers = ""
    for o in offers[:5]:
        tier = o.get("tier", "?")
        score = o.get("combined_score", "?")
        top_offers += f"**#{o.get('rank', '?')}** {o.get('name', '?')} — {tier} ({score})\n"

    intel = ctx.get("intelligence") or {}
    risks = intel.get("risks", [])
    advantages = intel.get("unfair_advantages", [])

    fields: list[dict] = [
        {"name": "Status", "value": "ready", "inline": True},
        {"name": "Top Offers", "value": top_offers[:1024] or "None generated", "inline": False},
    ]

    if advantages:
        fields.append(
            {
                "name": "Unfair Advantages",
                "value": "\n".join(f"• {a}" for a in advantages[:5])[:1024],
                "inline": False,
            }
        )
    if risks:
        fields.append(
            {
                "name": "Risks Identified",
                "value": "\n".join(f"• {r}" for r in risks[:5])[:1024],
                "inline": False,
            }
        )

    ob = ctx.get("onboarding") or {}
    fields.append(
        {
            "name": "Contact",
            "value": f"{ob.get('contact_name', '?')} — {ob.get('contact_email', '?')}",
            "inline": True,
        }
    )
    fields.append(
        {
            "name": "Industry",
            "value": (ob.get("target_industries") or "N/A")[:100],
            "inline": True,
        }
    )

    if errors:
        error_text = "\n".join(f"⚠️ **{step}**: {msg[:80]}" for step, msg in errors)
        fields.append({"name": "Errors / Warnings", "value": error_text[:1024], "inline": False})
        color = COLOR_WARN
    else:
        color = COLOR_OK

    notify(
        f"**{company}** onboarding pipeline complete. {len(offers)} offers generated, "
        f"CRM tasks assigned, campaign plan + kickoff email ready.",
        title=f"Pipeline Complete — {company}",
        fields=fields,
        color=color,
    )
