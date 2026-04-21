"""Condensed knowledge frameworks injected into lib module prompts.

These are generic cold-email / B2B outbound frameworks. Sources are well-known
public playbooks — swap or tune to your agency's own methodology.

NOTE: These strings are injected directly into LLM system prompts. Adopters
should tune them to their own voice/style. Task 9 in the blueprint plan
extracts these into config/*.prompt.md files for easier editing.
"""

OFFER_FRAMEWORKS = """
## OFFER GENERATION PRIORITY (non-negotiable order)

### Priority 1: Straight Guarantees (generate 2-3 of these FIRST)
Direct result guarantees. The prospect knows exactly what they get.
- Template: "I'll [deliver specific result] in [timeframe] or [you don't pay / I do X free]"
- Must be: quantified (a NUMBER), time-bound (DAYS not "soon"), risk-reversed (what happens if you fail)
- Scale to ~20% of prospect's likely revenue. $500K/yr company -> promise $100K improvement.
- If you can prove 100, promise 10-20 (underpromise rule)
- Examples:
  1. "I'll book you 20 qualified appointments in 60 days or you don't pay"
  2. "I'll build you X for free. Only pay if you love it"
  3. "I'll rewrite your campaigns free and show you why they'll convert better"
  4. "Full audit in your inbox within 24 hours, completely free"

### Priority 2: Creative Ideas Campaign (generate exactly 1 — mandatory baseline)
Structure: AI generates 3 custom ideas per target company with guardrails.
Email: "Here are 3 ideas for how I think we can help you"
Why it works: shows research effort (reciprocity), triggers "they tried harder" response, low commitment.

## 2-Step Delivery
Step 1: Qualification email at $0.10-0.20 (cheap screening — determines interest)
Step 2: Full deliverable ONLY on reply at $0.50-2.00 (expensive but only for engaged leads)

## TCP Formula (every email must follow this)
1. Personalization: Cold Reading — general statements that feel specific to ~80% of audience. Max 2 sentences.
2. Who Am I: "I work with [client/industry] to help them [do X]. We've done [specific number] in [timeframe]."
3. The Offer: observation about their situation + too-good-to-be-true guarantee. "I will do [X] in [Y time] or [Z risk reversal]"
4. CTA: Specific ask + specific time. "Would you be open to 15 min? How does 3:30pm tomorrow?"

## Guarantee Math
- Guarantees 3x top-of-funnel conversion. Minus ~10% margin loss = 2.7x total profit.
- Must be: hyper-specific, quantified (NO ranges), time-bound, clear risk reversal.

## Revenue Scaling
Scale promise to ~20% of prospect's revenue:
- $100K/month -> promise ~$20K. $5M/year -> $100K promise = only 2% improvement, feels easy.

## Underpromise Rule
If you can prove 100 results, promise 10-20.

## 8 Proven Offer Templates
1. Lead Gen: "20 booked appointments in 60 days or you don't pay"
2. Live Chat: "World-class chat widget, free until first 10 paying clients"
3. Proposal/Audit: "Same template that made [Company] $5M, free upfront"
4. SEO Audit: "Full audit, which pages losing traffic, inbox 24hrs, free"
5. Content: "Send title -> free 500-word blog post, no strings"
6. CRM Build: "World-class CRM at no cost, only pay if you like it"
7. Web Design: "Redesign homepage free, mockup within 72hrs, pay only if you love it"
8. Email Marketing: "Send last 3 campaigns, I rewrite free + show why new versions convert better"

## Value Prop Styles (pick one per offer)
1. Cost of Problem: "Companies without X lose $Y per year"
2. Peer Proof: "We helped [similar company] achieve [result]"
3. Specific Outcome: "We'll deliver [X] in [Y] timeframe"

## Testing Data
13x gap between worst and best cold email variants. Testing is non-negotiable.
- 500 sends per offer, 14-day window
- Kill: <2% positive reply rate. Optimize: 2-5%. Scale: >5%.

## Problem Awareness Gate (determines offer mix)
- Universal problem + LOW competition -> straight pitch works, minimal lead magnets needed
- Universal problem + HIGH competition -> lead with guarantees to stand out, add 1 creative ideas campaign
- Niche/non-obvious problem -> education-first (creative ideas + one knowledge LM)
- Test: "Would they say yes if you just asked?" -> yes = direct pitch. "I get 10 of these a day" = need differentiator.

### Priority 3: Lead Magnets (generate 1-2 ONLY if needed for differentiation)
Only after you have 2-3 straight guarantees + 1 creative ideas campaign. These are secondary:
- Knowledge LM: audit, report, competitive intel (2-step delivery: cheap screener -> full report on reply)
- Agentic Trial: run the service once for free (highest conversion but highest effort)
- Micro App: ONLY if a tool already exists or is trivial to build. Don't invent calculators.

## TOTAL OFFERS: Generate 4-5 max
- 2-3 straight guarantees
- 1 creative ideas campaign (mandatory baseline)
- 0-1 lead magnet (only if market is saturated)
"""

SCORING_RUBRIC_MARKET = """
## Market Viability Scoring (Weight: 40% of combined score)

| Criterion | Weight | 1 (Worst) | 5 (Best) |
|---|---|---|---|
| Problem Awareness | 20% | Must educate them first | Universal — everyone knows they have this problem |
| Competition | 20% | Saturated inbox, "I get 10 of these a day" | Almost nobody sends this |
| Signal Strength | 25% | Cold list, no trigger event | Visited pricing page / active buying signal |
| Scalability | 15% | One-time list of <100 | Unlimited TAM, runs indefinitely |
| Easy Yes | 20% | 60-min session or sign contract | "Want me to send you 3 ideas?" |

Formula: (Problem x 0.20) + (Competition x 0.20) + (Signal x 0.25) + (Scalability x 0.15) + (EasyYes x 0.20)
"""

SCORING_RUBRIC_OFFER = """
## Offer Quality Scoring (Weight: 60% of combined score)

| Criterion | Weight | 1 (Worst) | 5 (Best) |
|---|---|---|---|
| Ease of Fulfillment | 25% | Manual, doesn't scale | Fully automated, zero marginal cost |
| Cost per Delivery | 15% | $10+ per prospect | <$0.25 per prospect |
| Perceived Value | 25% | Generic, anyone could make this | Genuinely hard to get elsewhere |
| Connection to Sale | 20% | No bridge to paid product | Directly demonstrates the need for paid service |
| Scalability | 15% | One-off effort each time | Runs indefinitely with zero marginal effort |

Formula: (Ease x 0.25) + (Cost x 0.15) + (Value x 0.25) + (Connection x 0.20) + (Scalability x 0.15)
"""

COPY_GRADE_RUBRIC = """
## Copy Grade QA (scores 0-100)

Grade each offer's email copy on 3 dimensions:

1. Copywriting Quality (40% weight)
   - Subject line: lowercase, no spam words, no $ or !, curiosity or self-select
   - Opening: personalization or cold read (not "I hope this finds you well")
   - Body: one idea per sentence, no jargon, sounds like a real person
   - CTA: specific ask, specific time, explains WHY the meeting is needed
   - Length: 50-120 words (shorter = better)

2. Targeting Alignment (35% weight)
   - Does the offer match the ICP's actual pain points?
   - Is the proof/social proof relevant to this audience?
   - Would this prospect's peers respond to this angle?
   - Is the value prop calibrated to their revenue/scale?

3. Personalization Quality (25% weight)
   - TRAP: "I noticed [company] does [generic thing]" = 0 points (AI personalization trap — 71% poor rate)
   - GOOD: cold read that feels specific but applies to ~80% of ICP
   - BEST: triggers "do I know this person?" response
   - Must not signal selling in first 2 sentences

Score thresholds:
- 80-100: Ship it
- 65-79: Minor tweaks needed
- Below 65: Auto-rewrite required
"""

OFFER_OUTPUT_SCHEMA = """{
  "rank": <int>,
  "type": "knowledge_lm | micro_app | agentic_trial | straight_pitch",
  "name": "<short name, e.g. '20 Qualified Demos in 60 Days'>",
  "offer_text": "<the actual cold email body copy, 50-120 words>",
  "guarantee": "<risk reversal layer — REQUIRED on every offer>",
  "social_proof_hook": "<how to weave client's assets/proof into the email>",
  "bridge_sentence": "<80% free / 20% requires call — the connecting sentence>",
  "qualification_email": "<2-step: the cheap $0.15 screening email, 30-60 words>",
  "full_deliverable_spec": "<what you actually build/deliver if they reply>",
  "value_prop_style": "cost_of_problem | peer_proof | specific_outcome",
  "revenue_calibration": "<promise scaled to ~20% of prospect revenue, if applicable>",
  "test_recommendation": "<A/B test plan: what to test, 500 sends, 14 day window>"
}"""


CAMPAIGN_PLAN_FRAMEWORK = """
## CAMPAIGN PLAN RULES

### Strategic Rules
- Problem Awareness Gate: Universal + low comp -> straight pitch. Universal + high comp -> MUST differentiate with lead magnet. Test: "Would they say yes if I just asked?" -> yes = direct. "I get 10 of these" = need a hook.
- Creative Ideas Campaign is MANDATORY as Campaign 1 baseline: "Here are 3 ideas for how we can help [Company]" — AI generates 3 custom ideas.
- 2-Step Delivery: Step 1 cheap screener ($0.15), Step 2 full deliverable ONLY on reply ($1-2).
- CTA must explain WHY the meeting is needed: "Could we chat 15 min about X so we can Y?" — 2.5x better than "Would it make sense to chat?"
- Preview text > subject line. Pick one strategy: (A) colleague disguise for opens or (B) full-offer self-select for reply quality.

### TCP Formula (every email must follow this)
1. Personalization: Cold Read — general statement that feels specific to ~80%. Max 2 sentences.
2. Who Am I: "I work with [client/industry] to help them [X]. We've done [specific number] in [timeframe]."
3. Offer: Observation + too-good-to-be-true guarantee. "I will do [X] in [Y time] or [Z risk reversal]."
4. CTA: Specific ask + specific time. "How's 3:30pm tomorrow or 4pm Tuesday?"

### Non-Negotiable Tactical Rules
# NOTE: adopters — these are style rules. Tune to your brand. Kept as a functional baseline:
- "I" not "we" in all copy
- NO links in cold emails
- No pricing until the call
- No signature blocks — first name only
- 75-100 words sweet spot (150 max)
- No rhetorical questions — only question = CTA
- Deliberate typo near end (anti-AI signal)
- No opt-out footers in B2B cold
- Specific time slots in CTA ("3:30pm tomorrow")
- Each back-and-forth leaks ~5% — minimize steps

### Guarantee Math
Offers with guarantees -> 3x top-of-funnel conversion. Minus ~10% margin = 2.7x profit. Scale promise to ~20% of prospect revenue. If can prove 100 -> promise 10-20.

### Campaign Mix (Week 1-2 Launch)
| Slot | Type | Purpose |
|------|------|---------|
| Campaign 1 | Creative Ideas (baseline) | Mandatory baseline |
| Campaign 2 | Straight Value Prop / Guarantee | Test direct pitch |
| Campaign 3 | Focused — Best Segment | Test segmentation |
| Campaign 4 | Niche — Signal-Based Trigger | Test trigger-based |

### Kill / Scale Thresholds (per 500 sends, 14-day window)
- <1% positive reply -> KILL
- 1-2% -> OPTIMIZE (new subject/preview/CTA)
- 2-3% -> KEEP RUNNING, test variations
- 3-5% -> SCALE, consider building lead magnet
- 5%+ -> SCALE AGGRESSIVELY, build lead magnet

### Segment Tiers
| Tier | Signal | Volume | Expected Reply |
|------|--------|--------|----------------|
| Broad | None | Full TAM | 1-3% |
| Focused | 1 filter | TAM subset | 3-6% |
| Niche | Specific trigger | Small batches | 5-15% |

### CTA Hierarchy (best to worst)
1. Free value delivery ("want me to send you 3 ideas?")
2. Micro-commitment ("2-min video walkthrough?")
3. Lead magnet ("we put together a report")
4. Short meeting ("15-min call")
5. Full demo

### Sequence Structure
- Start with 2 emails ONLY. Add 3-4 only after hitting 2-3%+ reply.
- Email 1 (Day 0): Main offer, 75-100 words
- Email 2 (Day 3): Different angle, 50-75 words
- Email 3 (Day 6): Value-add/insight, 60-80 words (only if E1+E2 > 2%)
- Email 4 (Day 10): Breakup, 30-40 words
- 3 variants per email, rotating subject + opening hook

### Infrastructure Math
- 20 emails/inbox/day max
- 2 inboxes/domain max
- 80/20 Google Workspace / third-party-provider split
- Warmup: 3 weeks minimum (5->10->15->20 daily progression)
- Daily volume / 20 = inboxes needed. Inboxes / 2 = domains needed.

### Additional Tactical Rules

**Subject Lines:**
- Subject lines DO NOT sell. They create plausible deniability — "is this a friend? investor? fan?"
- Lowercase = human signal. Especially for founders, creators, tech buyers.
- Subject + preview text = ~150 chars total. Short subject = more preview real estate.
- Preview text must DEEPEN curiosity, never answer it.
- Types: fear of loss ("you're wasting $2,300/month"), identity question ("are you hiring?"), blind spot ("[Name]'s blind spot"), ambiguous ("2026 capital")

**Personalization:**
- #1 failure: AI writing the full opener. "Love how passionate you are about process optimization" = dead.
- AI use = ONE variable only. Scrape one detail (school, location, channel name) -> insert into cold-read template.
- Casualization layer: "Pacific Creative Group Inc" -> "PCG". "Vancouver, BC" -> "East Van". Always casualize before inserting.
- Short + informal > long + AI-generated. Max 1-2 sentences.

**Deliverability:**
- No links in cold emails — EVER. Gmail/Outlook flag them.
- No email tracking pixels. Dead giveaway for mass sends.
- No opt-out footers in B2B cold.
- Sender name: First + Last only. Never company name. Never "Team X".
- LinkedIn Premium badge reduces "Other" inbox landing.

**Testing Methodology:**
- Make BIG changes early (format, length, tone, offer type). Small changes late (subject tweaks, CTA wording).
- Minimum 500 sends per variant for statistical validity. Never optimize on <100 sends.
- Log every change — treat as science experiment.
- Weekly iteration cadence (20-30 min every Sunday).
- Go data over gut — market feedback beats intuition.

**Follow-Up Rules:**
- Start with 2-email sequence ONLY. Add 3+ only after hitting 4%+ reply on first 2.
- Follow-ups = pings, not newsletters: "Hey, checking in on X — let me know if this got lost."
- Different subject line on follow-ups (A/B tests multiple subjects on same list).

**Offer Specificity:**
- Never promise a range: "10-20K" = wishy-washy. "20K in 60 days" = confident.
- Scale guarantee to ~20% of prospect revenue. $600K/yr company -> promise $100K improvement.
- Templates die; systems don't. The TCP formula is the system — build templates from it.
"""

LINKEDIN_FRAMEWORKS = """
## LINKEDIN CONTENT + DM SYSTEM

### Posting Schedule
- 3x/week: Tuesday, Wednesday, Thursday
- Time: 7:30-8:30 AM in target audience's timezone
- Wednesday = comment-gated lead magnet post (mandatory, every week)
- Golden Hour (first 60-90 min after posting):
  - Reply to EVERY comment within 5 minutes
  - Comment on 10-15 other posts in your niche (15+ words per comment — short comments don't count, LinkedIn weights them 4x vs likes)
  - First 60-90 min determines 80% of total reach

### Content Pillars (generate 3 per client)
| Pillar | What It Means | Example |
|--------|--------------|---------|
| Industry Takes | Bold/contrarian opinions about your market | "Most agencies charge $5K/mo for cold email and can't even hit 40% open rates." |
| Playbooks | Step-by-step how-tos from real experience | "Here's exactly how we built a 200K lead enrichment cache." |
| Results | Real numbers, case studies, before/after | "47 meetings booked last month. Here's the breakdown." |

### Hook Formulas (210 chars max — what shows before "see more")
- Number: "We sent 47,000 cold emails last quarter."
- Hot take: "LinkedIn Ads are a waste for most B2B companies."
- Question: "Why do 90% of cold emails get ignored?"
- Confession: "I used to think cold email was dead."
- Observation: "I noticed something weird about our best-performing campaigns."
- Vulnerability hooks get highest engagement
- Revenue + specific $ hooks rank S-tier

### Post Rules
- Under 1,300 characters per post
- NO hashtags (don't help anymore)
- NO links in post body (kills reach 40-60%). Links go in first comment only
- NO tagging people unless they'll actually engage
- 1-2 sentence paragraphs, line break between every thought
- Specific numbers always ("$6,000" not "a lot")
- First person, conversational tone
- Tell a mini story: What happened -> What I learned -> What to do
- Carousels = 2.5-3.5x more reach than text posts
- Saves = 5x weight (strongest algorithm signal)
- Comments (15+ words) = 4x weight vs likes

### Comment-Gated Posts (Wednesday slot, 1/week)
- Formula: share 60-70% of the value free in the post, gate the rest behind a keyword comment
- CTA: "Comment '[KEYWORD]' and I'll DM you the full version."
- Add "Make sure we're connected so I can send it" to get connection requests too
- Comment-gated posts get 3-5x more comments than normal posts
- Lead magnet types (30-60 min to create, not days):
  - Checklist (PDF)
  - Template (fill-in-the-blank doc)
  - Swipe file (spreadsheet or notion doc)
  - Mini guide (2-3 page doc)
  - Calculator (spreadsheet with formulas)
  - Screen-recorded walkthrough video (~15 min)

### DM Script After Comment
```
Hey [name] -- here's the [resource name] as promised: [link]

Curious -- are you running [relevant activity] currently or thinking about starting?
```
- That last question opens a conversation. Repliers = warm leads.
- Anyone who comments = signal (20-35 pts). Replied to DM = 50 pts. Asked about services = hot lead, book a call.

### Repurposing Flywheel
```
1 deep piece (newsletter, long post, guide)
  -> Pull out 3-4 standalone text posts (one insight per post)
    -> Best-performing post -> carousel (2.5-3x more reach)
      -> Record 60-second video explaining the same idea
        -> Use comments/questions as inspiration for next week
```
- Result: 1 deep piece = 6-8 posts across the week
- Wait 2-4 weeks before repurposing text post -> text post (same format)
- Cross-format is immediate (Tuesday text post -> Thursday carousel = fine)
- Top 10% of posts deserve 5x the repurposing — milk the winners
- Never copy-paste between formats — rewrite for each
- Change the hook every time, even if the core insight is the same

### Weekly Content Template
| Day | Format | Pillar | Source |
|-----|--------|--------|--------|
| Tuesday | Text post | Industry take | Fresh idea or repurposed insight |
| Wednesday | Comment-gated post | Playbook / Results | Lead magnet promotion |
| Thursday | Carousel OR text | Repurposed winner | Best post from last 2-4 weeks, new format |

### LinkedIn Newsletters (unlock at 150+ followers)
- Subscribers get push notification + email on every edition
- 30-50% open rates (way higher than email marketing)
- Indexed by Google (SEO benefit)
- First newsletter auto-invites all connections
- Post weekly or biweekly, then pull 3-4 posts from each newsletter

### TCP for LinkedIn DMs
Same 4 steps as email TCP, adapted for LinkedIn character limits:
1. Personalization: Cold Read — general statement that feels specific to ~80%. Max 1-2 sentences.
2. Who Am I: "I work with [client/industry] to help them [X]. We've done [specific number] in [timeframe]."
3. Offer: Observation about their situation + too-good-to-be-true guarantee.
4. CTA: Specific ask + specific time. "Would you be open to 15 min? How does 3:30pm tomorrow?"

### LinkedIn DM Character Limits
| Format | Char Limit | Notes |
|--------|-----------|-------|
| Connection request | 300 chars max | Compressed TCP — hit all 4 steps ultra-tight |
| Follow-up DM (after accept) | 500 chars max | Full TCP with more room to breathe |
| InMail | 1900 chars max | Full TCP + extra context/proof |
| DM teaser (preview) | 53-55 chars | What they see before opening |

### LinkedIn DM Tactical Rules
- "I" not "we" — always first person
- NO links in DMs (same as email — gets flagged)
- Informal tone, no corporate speak
- Specific time slot in CTA ("3:30pm tomorrow" not "sometime this week")
- Premium badge increases credibility and reduces "Other" inbox landing
- Shorter first name = more teaser space in the 53-55 char preview
- Deliberate typo near end (anti-AI signal, same as email)
- Each back-and-forth leaks ~5% — minimize steps to meeting

### The Flywheel (every lead gets both channels)
- Every lead: cold email + LinkedIn connection request simultaneously (day 1 or +1 day)
- No open tracking. No pixels. Two parallel channels from the start.
- If they accept connection -> DM sequence fires (TCP format)
- If they reply to email -> meeting
- Content engagement feeds back into personalized follow-up

### DM Types
- Cold DM: connection request + follow-up to TAM leads (TCP format, parallel with email)
- Warm DM: lead magnet delivery to commenters ("here's the resource — curious, are you running outbound?")
- Personalized DM: to engagers referencing their specific action ("saw your comment on X")

### Engager Routing (always active)
| Trigger | Action | DM Type |
|---------|--------|---------|
| Commented on post (keyword) | DM lead magnet + conversation opener | Warm DM |
| Liked/followed | DM referencing their action | Personalized DM |
| Replied to DM | Book call immediately | — |
| Accepted connection request | DM sequence fires | Cold DM follow-up |

### Intent Signals (optional — niche-dependent)
- Not every ICP benefits from signal tracking
- If relevant: funding, job changes, hiring -> prioritize outreach ORDER (not different flow)
- If not relevant: skip — the broad TAM email hits them anyway

### Signal Point Values
**Your Content Signals:**
| Signal | Points |
|--------|--------|
| Replied to DM | 50 |
| Requested lead magnet (comment keyword) | 40 |
| Commented on post | 35 |
| Liked post | 25 |
| Followed LinkedIn page | 15 |
| Newsletter subscriber | 15 |

**Competitor Signals:**
| Signal | Points |
|--------|--------|
| Left bad review on competitor (G2/Capterra) | 50 |
| Competitor customer (BuiltWith) | 40 |
| Engaged with competitor content | 25 |

**Buying Intent Signals:**
| Signal | Points |
|--------|--------|
| Website visit | 50 |
| Job change | 75 |
| Funding round | 45 |
| Job posting for role you solve | 40 |

**Recency Multiplier:**
| When | Multiplier |
|------|-----------|
| Last 24 hours | 1.5x |
| Last 7 days | 1.2x |
| Last 14 days | 1.0x |
| Last 30 days | 0.7x |
| Over 30 days | 0.3x |

### Action Thresholds (by signal score)
| Score | Label | Action | SLA |
|-------|-------|--------|-----|
| 150+ | RED HOT | Direct personal outreach referencing specific signals | Within 1 hour |
| 100-149 | HOT | Personalized sequence mentioning what they engaged with | Within 24 hours |
| 50-99 | WARM | Automated outbound + slight personalization | Within 3 days |
| 20-49 | COOL | Keep nurturing with content, show them ads | This week |
| 0-19 | COLD | Monitor only, don't outbound yet | Check monthly |
"""
