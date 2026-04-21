"""Generate, grade, and rank cold email offers for a new client.

Usage:
    python3 pipeline/lib/offer_generator.py --client-id <uuid>
    python3 pipeline/lib/offer_generator.py --client-id <uuid> --dry-run

Phases:
    A  Problem awareness gate — classifies market type, recommends offer mix
    B  Generate offers — Opus produces 4-5 offers using all frameworks
    B5 Copy grade — Sonnet QA-scores every offer, auto-rewrites below 65
    C  Score & rank — dual rubric (market + offer), tier assignment, final ranking

Estimated cost: ~$0.50 per run (1 Opus call + 2 Sonnet calls).
"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from pipeline._helpers import (
    load_client_context,
    call_sonnet_json,
    call_sonnet_consensus,
    call_opus_json,
    fmt_context,
    update_onboarding_field,
    get_supabase,
    PROJECT_ROOT,
)
from pipeline.lib._knowledge import (
    OFFER_FRAMEWORKS,
    SCORING_RUBRIC_MARKET,
    SCORING_RUBRIC_OFFER,
    COPY_GRADE_RUBRIC,
    OFFER_OUTPUT_SCHEMA,
)


# ---------------------------------------------------------------------------
# Phase A — Problem awareness gate
# ---------------------------------------------------------------------------

def problem_awareness_gate(ctx):
    system = (
        "You are a cold email strategist. Assess the market and recommend an offer mix.\n\n"
        "ALWAYS lead with straight guarantees. Creative ideas campaign is mandatory.\n"
        "Lead magnets are secondary — only if the market is saturated.\n\n"
        "Return JSON:\n"
        "- problem_type: 'universal' | 'niche' | 'mixed'\n"
        "- competition_level: 'low' | 'medium' | 'high'\n"
        "- market_type: 'universal_low_comp' | 'universal_high_comp' | 'niche_any' | 'mixed'\n"
        "- recommended_mix: {straight_guarantee: N, creative_ideas: 1, lead_magnet: N} (total 4-5)\n"
        "- reasoning: 2-3 sentences"
    )
    user = (
        "Assess this client's market and recommend an offer type mix.\n\n"
        f"{fmt_context(ctx)}"
    )
    # 3-agent consensus — majority vote on market type
    votes = call_sonnet_consensus(system, user, n=3, max_tokens=1000)
    if not votes:
        return call_sonnet_json(system, user)

    # Majority vote on market_type
    from collections import Counter
    market_types = Counter(v.get("market_type", "mixed") for v in votes)
    comp_levels = Counter(v.get("competition_level", "medium") for v in votes)
    winner_market = market_types.most_common(1)[0][0]
    winner_comp = comp_levels.most_common(1)[0][0]

    # Use the vote that matches the majority market_type
    result = next((v for v in votes if v.get("market_type") == winner_market), votes[0])
    result["market_type"] = winner_market
    result["competition_level"] = winner_comp
    result["consensus"] = f"{len(votes)} agents voted: {dict(market_types)}"
    return result


# ---------------------------------------------------------------------------
# Phase B — Generate offers
# ---------------------------------------------------------------------------

def generate_offers(ctx, gate):
    system = (
        "You are a cold email offer strategist. Generate 4-5 offers ONLY.\n\n"
        f"{OFFER_FRAMEWORKS}\n\n"
        "GENERATION ORDER (follow exactly):\n"
        "1. FIRST generate 2-3 straight guarantee offers:\n"
        "   - Direct result promise: 'I'll [deliver X] in [Y days] or [you don't pay]'\n"
        "   - Must be a BUSINESS RESULT the prospect cares about (meetings booked, revenue, demos, pipeline)\n"
        "   - NOT delivery speed ('audit in 24 hours') — that's a feature, not a result\n"
        "   - Quantified: a specific NUMBER. Time-bound: specific DAYS. Risk-reversed: what if you fail.\n"
        "   - Scale to ~20% of prospect revenue. If can prove 100, promise 10-20.\n"
        "2. THEN generate exactly 1 Creative Ideas Campaign (mandatory baseline):\n"
        "   - '3 custom ideas for how I'd help [Company] do [X]'\n"
        "3. OPTIONALLY 0-1 lead magnet IF the market is saturated (competitive audit, free deliverable)\n\n"
        "COPY RULES:\n"
        "- offer_text MUST follow the TCP formula:\n"
        "  1. Cold read (1-2 sentences, feels specific to 80%)\n"
        "  2. Who Am I ('I work with [named client] to help them [X]. Done [number] in [time].')\n"
        "  3. Offer + guarantee ('I will [X] in [Y] or [Z]')\n"
        "  4. CTA with specific time ('how does 3:30pm tomorrow work?')\n"
        "- 75-100 words per offer_text. Count them.\n"
        "- 'I' never 'we'. No links. No pricing. First name sign-off.\n"
        "- Social proof: ONLY use brands from the client's 'Brands We Can Name-Drop' field.\n"
        "- One deliberate typo near the end of each email.\n"
        "- qualification_email: 30-50 words (2-step cheap screener).\n\n"
        "Return JSON: {\"offers\": [<array of offer objects>]}\n\n"
        f"Each offer object schema:\n{OFFER_OUTPUT_SCHEMA}"
    )
    user = (
        "Generate offers for this client.\n\n"
        f"CLIENT CONTEXT:\n{fmt_context(ctx)}\n\n"
        f"MARKET GATE RESULT:\n"
        f"Market type: {gate.get('market_type')}\n"
        f"Recommended mix: {json.dumps(gate.get('recommended_mix', {}))}\n"
        f"Reasoning: {gate.get('reasoning', '')}"
    )
    result = call_opus_json(system, user, max_tokens=8192)

    if isinstance(result, list):
        return result
    return result.get("offers", [])


# ---------------------------------------------------------------------------
# Phase B.5 — Copy grade
# ---------------------------------------------------------------------------

def copy_grade(offers, ctx):
    system = (
        "You are a cold email copy grader. Score every offer's email copy.\n\n"
        f"{COPY_GRADE_RUBRIC}\n\n"
        "For each offer, return:\n"
        "- rank: the offer's rank (so we can match back)\n"
        "- copywriting_score: 0-100\n"
        "- targeting_score: 0-100\n"
        "- personalization_score: 0-100\n"
        "- overall_copy_score: weighted (copywriting*0.40 + targeting*0.35 + personalization*0.25)\n"
        "- issues: [list of strings]\n"
        "- rewritten_offer_text: string or null (provide ONLY if overall_copy_score < 65)\n"
        "- rewritten_qualification_email: string or null (provide ONLY if overall_copy_score < 65)\n\n"
        "Return JSON: {\"grades\": [<array>]}"
    )
    user = (
        f"CLIENT CONTEXT:\n{fmt_context(ctx)}\n\n"
        f"OFFERS TO GRADE:\n{json.dumps(offers, indent=2)}"
    )
    result = call_sonnet_json(system, user, max_tokens=4096)

    grades = result.get("grades", []) if isinstance(result, dict) else result

    grade_map = {g["rank"]: g for g in grades}
    rewrite_count = 0

    for offer in offers:
        g = grade_map.get(offer.get("rank"))
        if not g:
            offer["copy_score"] = None
            offer["copy_issues"] = []
            continue

        offer["copy_score"] = g.get("overall_copy_score")
        offer["copy_issues"] = g.get("issues", [])

        if g.get("rewritten_offer_text"):
            offer["offer_text"] = g["rewritten_offer_text"]
            rewrite_count += 1
        if g.get("rewritten_qualification_email"):
            offer["qualification_email"] = g["rewritten_qualification_email"]

    return offers, rewrite_count


# ---------------------------------------------------------------------------
# Phase C — Score and rank
# ---------------------------------------------------------------------------

def score_and_rank(offers, ctx):
    system = (
        "You are a cold email campaign analyst. Score each offer on two rubrics.\n\n"
        f"{SCORING_RUBRIC_MARKET}\n\n"
        f"{SCORING_RUBRIC_OFFER}\n\n"
        "For each offer, return:\n"
        "- rank: the offer's current rank\n"
        "- market_scores: {problem_awareness: 1-5, competition: 1-5, signal_strength: 1-5, scalability: 1-5, easy_yes: 1-5}\n"
        "- offer_scores: {ease: 1-5, cost: 1-5, value: 1-5, connection: 1-5, scalability: 1-5}\n"
        "- market_score: weighted avg\n"
        "- offer_score: weighted avg\n"
        "- combined_score: (market_score * 0.4) + (offer_score * 0.6)\n"
        "- tier: 'launch' (4.0+), 'test' (3.5-3.9), 'backlog' (3.0-3.4), 'kill' (<2.5)\n\n"
        "Return JSON: {\"scored\": [<array>]}"
    )
    user = (
        f"CLIENT CONTEXT:\n{fmt_context(ctx)}\n\n"
        f"OFFERS TO SCORE:\n{json.dumps(offers, indent=2)}"
    )
    # 3-agent consensus scoring — average scores across agents
    all_results = call_sonnet_consensus(system, user, n=3, max_tokens=4096)
    if not all_results:
        all_results = [call_sonnet_json(system, user, max_tokens=4096)]

    # Merge: average scores across all agents per offer rank
    from collections import defaultdict
    score_accum = defaultdict(lambda: {"market": [], "offer": [], "combined": [], "tiers": []})

    for result in all_results:
        scored = result.get("scored", []) if isinstance(result, dict) else result
        for s in scored:
            rank = s.get("rank")
            if rank is None:
                continue
            score_accum[rank]["market"].append(s.get("market_score", 0))
            score_accum[rank]["offer"].append(s.get("offer_score", 0))
            score_accum[rank]["combined"].append(s.get("combined_score", 0))
            score_accum[rank]["tiers"].append(s.get("tier", "backlog"))
            if "market_scores" not in score_accum[rank]:
                score_accum[rank]["market_scores"] = s.get("market_scores", {})
                score_accum[rank]["offer_scores"] = s.get("offer_scores", {})

    for offer in offers:
        acc = score_accum.get(offer.get("rank"))
        if not acc or not acc["combined"]:
            offer["market_score"] = 0
            offer["offer_score"] = 0
            offer["combined_score"] = 0
            offer["score_breakdown"] = {}
            offer["tier"] = "kill"
            continue

        offer["market_score"] = round(sum(acc["market"]) / len(acc["market"]), 2)
        offer["offer_score"] = round(sum(acc["offer"]) / len(acc["offer"]), 2)
        offer["combined_score"] = round(sum(acc["combined"]) / len(acc["combined"]), 2)
        offer["score_breakdown"] = {
            "market": acc.get("market_scores", {}),
            "offer": acc.get("offer_scores", {}),
        }
        # Majority vote on tier
        from collections import Counter
        tier_votes = Counter(acc["tiers"])
        offer["tier"] = tier_votes.most_common(1)[0][0]
        offer["consensus_votes"] = len(all_results)

    # Never auto-kill straight guarantees before testing
    for offer in offers:
        if offer.get("type") == "straight_pitch" and offer.get("tier") == "kill":
            offer["tier"] = "test"

    offers.sort(key=lambda o: o.get("combined_score", 0), reverse=True)
    for i, offer in enumerate(offers):
        offer["rank"] = i + 1

    return offers


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def run_offer_generator(client_id, dry_run=False):
    print(f"[Offer Generator] Client: {client_id}  dry_run={dry_run}\n")

    ctx = load_client_context(client_id)
    if not ctx.get("onboarding"):
        print("ERROR: No onboarding record found for this client.")
        sys.exit(1)

    # Phase A
    print("[Phase A] Problem awareness gate...")
    gate = problem_awareness_gate(ctx)
    print(f"  Market type: {gate.get('market_type')}")
    print(f"  Mix: {json.dumps(gate.get('recommended_mix', {}))}")
    print(f"  Reasoning: {gate.get('reasoning', '')}\n")

    # Phase B
    print("[Phase B] Generating offers (Opus)...")
    offers = generate_offers(ctx, gate)
    print(f"  Generated {len(offers)} offers\n")

    # Phase B.5
    print("[Phase B.5] Copy grading...")
    offers, rewrite_count = copy_grade(offers, ctx)
    print(f"  Graded {len(offers)} offers, {rewrite_count} rewritten\n")

    # Phase C
    print("[Phase C] Scoring and ranking...")
    offers = score_and_rank(offers, ctx)

    # Print top 5 summary
    print(f"\n{'='*70}")
    print(f"  TOP 5 OFFERS")
    print(f"{'='*70}")
    print(f"  {'#':<4} {'Name':<35} {'Mkt':>5} {'Ofr':>5} {'Comb':>6} {'Tier':<8}")
    print(f"  {'-'*4} {'-'*35} {'-'*5} {'-'*5} {'-'*6} {'-'*8}")
    for o in offers[:5]:
        print(
            f"  {o['rank']:<4} {o['name'][:35]:<35} "
            f"{o.get('market_score', 0):>5.2f} "
            f"{o.get('offer_score', 0):>5.2f} "
            f"{o.get('combined_score', 0):>6.2f} "
            f"{o.get('tier', '?'):<8}"
        )
    print()

    # Always save full offer data to .tmp/ (campaign-plan reads this)
    tmp_dir = PROJECT_ROOT / ".tmp" / "offers"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    offers_path = tmp_dir / f"{client_id}.json"
    offers_path.write_text(json.dumps(offers, indent=2), encoding="utf-8")
    print(f"[Saved] Full offer data -> {offers_path}")

    if dry_run:
        print("[Dry Run] Skipping database save.")
        return offers

    # Save to DB — map to existing client_offers columns
    sb = get_supabase()
    sb.table("client_offers").delete().eq("client_id", client_id).execute()

    for o in offers:
        # Core row using existing columns
        row = {
            "client_id": client_id,
            "name": o.get("name"),
            "offer_type": o.get("type"),
            "description": o.get("offer_text"),
            "email_cta": o.get("qualification_email"),
            "tier": o.get("tier"),
            "sort_order": o.get("rank"),
            "is_active": True,
        }
        # Try extended columns (may not exist yet)
        extended = {
            "guarantee": o.get("guarantee"),
            "social_proof_hook": o.get("social_proof_hook"),
            "bridge_sentence": o.get("bridge_sentence"),
            "qualification_email": o.get("qualification_email"),
            "full_deliverable_spec": o.get("full_deliverable_spec"),
            "value_prop_style": o.get("value_prop_style"),
            "revenue_calibration": o.get("revenue_calibration"),
            "market_score": o.get("market_score"),
            "offer_score": o.get("offer_score"),
            "combined_score": o.get("combined_score"),
            "score_breakdown": json.dumps(o.get("score_breakdown", {})),
            "copy_score": o.get("copy_score"),
            "test_recommendation": o.get("test_recommendation"),
        }
        try:
            sb.table("client_offers").insert({**row, **extended}).execute()
        except Exception:
            # Fall back to core columns only
            sb.table("client_offers").insert(row).execute()

    update_onboarding_field(client_id, "offer_gate", gate)
    print(f"[Saved] {len(offers)} offers written to client_offers.")
    return offers


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Generate cold email offers for a client")
    parser.add_argument("--client-id", required=True, help="Client UUID")
    parser.add_argument("--dry-run", action="store_true", help="Skip database writes")
    args = parser.parse_args()
    run_offer_generator(args.client_id, dry_run=args.dry_run)
