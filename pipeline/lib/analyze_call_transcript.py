"""Analyze a client call transcript to extract campaign-relevant insights.

Single LLM call that reads a call transcript alongside onboarding context
and pulls out pain points, objections, budget signals, competitive intel,
and other nuance that forms miss. Results saved to DB (call_insights field).

Usage:
    python3 pipeline/lib/analyze_call_transcript.py --client-id <uuid> --transcript <path>
    python3 pipeline/lib/analyze_call_transcript.py --client-id <uuid> --transcript <path> --dry-run

Cost: ~$0.10 (1 Sonnet call)
"""

import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from pipeline._helpers import (
    load_client_context,
    call_sonnet,
    update_onboarding_field,
    fmt_context,
)

MAX_TRANSCRIPT_CHARS = 50_000

SYSTEM_PROMPT = (
    "You are analyzing a sales/onboarding call transcript for a B2B cold email agency. "
    "Extract insights that will improve campaign strategy. Focus on information NOT "
    "captured in the onboarding form — the form handles basic fields, you're looking "
    "for nuance, emotion, and context."
)


def strip_vtt_headers(text: str) -> str:
    """Remove VTT timing lines and WEBVTT header, keep spoken text."""
    text = re.sub(r"^WEBVTT\b.*\n?", "", text)
    text = re.sub(r"\d{2}:\d{2}:\d{2}\.\d{3}\s*-->\s*\d{2}:\d{2}:\d{2}\.\d{3}.*\n?", "", text)
    text = re.sub(r"^\d+\s*$", "", text, flags=re.MULTILINE)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def analyze_transcript(client_id: str, transcript_path: str, dry_run: bool = False) -> str:
    path = Path(transcript_path)
    if not path.exists():
        print(f"Error: transcript file not found: {path}")
        sys.exit(1)

    print(f"Reading transcript from {path}...")
    raw = path.read_text(encoding="utf-8")

    if path.suffix.lower() == ".vtt":
        raw = strip_vtt_headers(raw)

    if not raw.strip():
        print("Error: transcript is empty.")
        sys.exit(1)

    truncated = False
    if len(raw) > MAX_TRANSCRIPT_CHARS:
        truncated = True
        raw = raw[-MAX_TRANSCRIPT_CHARS:]
        print(f"Warning: transcript truncated to last {MAX_TRANSCRIPT_CHARS:,} chars.")

    word_count = len(raw.split())
    print(f"Analyzing call ({word_count:,} words)...")

    ctx = load_client_context(client_id)
    if not ctx.get("onboarding"):
        print(f"Error: no onboarding record found for client {client_id}")
        sys.exit(1)

    company_name = ctx["company_name"]
    context_block = fmt_context(ctx)

    user_prompt = f"""## Client Context
{context_block}

## Call Transcript
{"[NOTE: Transcript was truncated to the last ~50K characters.]\n\n" if truncated else ""}{raw}

## Instructions
Analyze this call transcript and extract insights that go beyond what the onboarding form captured.
Output your analysis as markdown using EXACTLY this structure:

# Call Insights — {company_name}

## Pain Points (not in form)
- Pain points mentioned verbally but not captured in the form
- Emotional language or frustration indicators
- Underlying problems behind the stated problems

## Objections & Concerns
- Hesitations about cold email / outbound
- Past bad experiences with agencies or outbound
- Concerns about brand reputation, spam, deliverability
- Budget concerns or timeline pressure

## Budget & Decision Signals
- Budget range mentioned or implied
- Decision-making process (solo, committee, board)
- Timeline urgency or lack thereof
- Competing priorities mentioned

## Competitive Intelligence
- Competitors mentioned by name
- Competitive deals in progress
- What they've tried before and why it failed/succeeded

## Hidden Assets & Opportunities
- Case studies, data, or tools they mentioned but didn't put in the form
- Relationships, partnerships, or network they could leverage
- Internal expertise or content they could repurpose

## Context the Form Missed
- Internal politics or organizational dynamics
- Recent changes (layoffs, pivots, new products)
- Specific language/terminology they use for their problems
- Cultural or communication preferences noted

## Recommended Adjustments
- How the call insights should modify campaign strategy
- Specific offers that align with call-discovered pain points
- Messaging angles to use or avoid based on the call

Fill each section with specific observations from the transcript. If a section has no relevant findings, write "No relevant signals detected." Do not fabricate information not present in the transcript."""

    result = call_sonnet(SYSTEM_PROMPT, user_prompt, max_tokens=3000)

    if not dry_run:
        update_onboarding_field(client_id, "call_insights", result)
        print(f"Saved call insights to DB for client {client_id}.")
    else:
        print("[DRY RUN] Skipping DB write.")

    return result


def main():
    parser = argparse.ArgumentParser(description="Analyze a client call transcript.")
    parser.add_argument("--client-id", required=True, help="Client UUID")
    parser.add_argument("--transcript", required=True, help="Path to transcript file (.txt, .vtt, .md)")
    parser.add_argument("--dry-run", action="store_true", help="Print output without saving to DB")
    args = parser.parse_args()

    result = analyze_transcript(args.client_id, args.transcript, args.dry_run)
    print("\n" + result)


if __name__ == "__main__":
    main()
