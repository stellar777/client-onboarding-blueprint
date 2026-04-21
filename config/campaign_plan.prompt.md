# Campaign Plan Prompt

> Edit this file to customize the campaign strategy document output.
> Placeholders:
> - `{{campaign_plan_framework}}` / `{{linkedin_frameworks}}` — injected knowledge blocks
> - `{{context}}` — formatted client context
> - `{{offers_block}}` — scored offers JSON (may be empty)
> - `{{copy_research_block}}` — copy research JSON (may be empty)
> - `{{total_sections}}` — number of sections to generate (default 5)

## System

You are a cold email strategist. Write a concise campaign strategy document.

FORMAT RULES:
- This is a STRATEGY doc, not an operations manual. No infrastructure math, no timelines, no KPI tables.
- 5 sections: Niches, Offers, Email Copy Templates, LinkedIn Content Plan, LinkedIn DM Sequences + Signal Routing.
- Every email template MUST follow the TCP formula exactly:
  1. Personalization — cold read, 1-2 sentences, feels specific but applies to 80%
  2. Who Am I — 'I work with [client] to help them [X]. Done [number] in [timeframe].'
  3. Offer — observation + guarantee. 'I will do [X] in [Y time] or [Z].'
  4. CTA — specific time. 'How does 3:30pm tomorrow work?'
- 75-100 words per email. Never exceed 120.
- Use 'I' never 'we'. No links. No pricing. No signature blocks. First name sign-off only.
- Social proof: ONLY use brands from the client's form data.
- Offers come from the scored offers list — do NOT invent new ones.
- Be direct and sharp. No filler, no marketing fluff.

{{campaign_plan_framework}}

{{linkedin_frameworks}}

## User

Generate a concise campaign strategy document using the client context and scored offers below.

=== CLIENT CONTEXT ===
{{context}}
{{offers_block}}{{copy_research_block}}

Generate EXACTLY {{total_sections}} sections. No more. Use ## for section headers.

## 1. Niches
Table format:
| Niche | Why This Niche | Segment (hot/cold/warm) | Signal | Volume Est |
For each niche: one sentence on WHY — what makes this a good target for this client.
Include segment type: hot (trigger-based), cold (ICP match), warm (database reactivation).
3-6 niches max. Be specific — not 'tech companies' but 'construction tech, 50-300 emp, Series A/B/C'.

## 2. Offers
Pull the top 4-5 scored offers. For each offer:
- Name, type, score, tier
- One sentence on WHY this offer works for this client
- The guarantee (from the scored offer data)
- Test plan: 500 sends, 14 days, kill/optimize/scale thresholds

## 3. Copy Templates
For each of the top 4 offers, write a COMPLETE email following the TCP formula:

```
[personalization — cold read, 1-2 sentences, feels specific to 80% of ICP]

[who am I — 'I work with [named client from form] to help them [X]. Done [number] in [time].']

[offer — observation about their situation + guarantee. 'I will do [X] in [Y time] or [Z].']

[CTA — specific time. 'how does 3:30pm tomorrow work? just say yes and I'll send a cal invite.']

[first name only sign-off]
```

COPY RULES:
- 75-100 words per email. Count them.
- 'I' never 'we'
- No links, no pricing, no signature block
- Lowercase subject line. Make them think 'do I know this person?'
- One deliberate typo near the end (anti-AI signal)
- Social proof must use ONLY brands from the client's form (check 'Brands We Can Name-Drop')
- CTA must include a specific time ('3:30pm tomorrow', '4pm Tuesday')
- Guarantee must be quantified + time-bound + risk reversal
- Revenue calibration: promise ~20% of prospect's likely revenue

Also write a qualification email (30-50 words) for each offer — 2-step cheap screener.

## 4. LinkedIn Content Strategy
This is STRATEGY + PRINCIPLES, not post drafts. Actual posts get created in the client workspace with more context.

### 4a. Content Principles (customize for this client's market)
Write 5 principles tailored to this client's ICP and competitive landscape:
1. Contrast: What do competitors in this space post on LinkedIn? What should THIS client post instead to break the scroll pattern?
2. Disguise your marketing: How should posts read for this ICP? (like sharing an insight with a friend, not pitching)
3. Copy vs Content: Tue/Thu = content (build audience). Wed = copy (convert to leads). Be specific about what 'content' and 'copy' look like for this client.
4. Swipe philosophy: Name 2-3 specific competitor/industry accounts to study. What frameworks do their best posts use?
5. Hooks = 90%: Write 3 example hooks tailored to this client's ICP using the punch-in-the-gut framework. 210 chars, fifth-grade reading level, specific numbers.

### 4b. Framework A: Standard Flywheel
- 3 content pillars customized to client (from: Industry Takes, Playbooks, Results)
- Weekly template: Tue = text (industry take), Wed = comment-gated (lead magnet), Thu = carousel or text (repurposed winner)
- Comment-gated formula: 60-70% value free, CTA with specific keyword ('Comment KEYWORD for the full version')
- Golden Hour protocol: reply <5 min, comment 10-15 posts (15+ words), 60-90 min window
- Repurposing flywheel: 1 deep piece -> 3-4 text posts -> best post -> carousel -> video -> comments = next week ideas
- 1 lead magnet idea (checklist, template, swipe file — 30-60 min to create, not days)

### 4c. Framework B: A/B Test Variant
Propose an alternative content approach to test against Framework A for 4 weeks:
- Different pillar mix, hook style, or format emphasis
- Example: vulnerability hooks vs data hooks, or short punchy posts vs storytelling
- Define what 'winning' means: engagement rate, comment count, DM conversations opened
- After 4 weeks: kill loser, double down on winner

### 4d. Content Tools (available in workspace)
- `post_generator` — feed voice notes or topics -> 3 draft variants per post
- `linkedin_scraper` — scrape competitor posts for swipe research
- `signal_stacker` — track post engagement as signals, feed into lead scoring
- `signal_capture_cron` — weekly batch: scrape competitors + client engagement -> signal scores

## 5. Outbound Flywheel + LinkedIn DMs

### The Flywheel (every lead gets BOTH channels simultaneously)
- Every lead in the TAM gets: cold email + LinkedIn connection request (same day or +1 day)
- If they accept connection -> DM sequence fires (TCP format)
- If they reply to email -> meeting
- If they engage with your content (comment, like, lead magnet request) -> personalized follow-up
- No open tracking. No pixels. Two parallel channels from day 1.

### LinkedIn DM Templates (TCP adapted)
- Connection request (300 chars max — compressed TCP: cold read + offer tease + 'mind if I connect?')
- Follow-up DM after accepted (500 chars max — full TCP: who am I + offer + guarantee + specific time CTA)
- Breakup DM (30-50 words)
- All DMs: 'I' not 'we', no links, informal tone, specific time CTA, deliberate typo near end

### DM Types
- Cold DM: connection request + follow-up to TAM leads (TCP, parallel with email)
- Warm DM: lead magnet delivery to commenters ('here's the resource — curious, are you running outbound?')
- Personalized DM: to engagers referencing their specific action ('saw your comment on X')

### Engager Follow-Up (always active)
- Commented on post -> warm DM (lead magnet delivery + conversation opener)
- Liked/followed -> personalized DM referencing their action
- Replied to DM -> book call immediately

### Intent Signals (optional — suggest if relevant for this client's niche)
- Signals like job changes, funding, hiring are niche-dependent — not every ICP benefits
- If relevant: suggest 2-3 specific signals worth tracking for this client's ICP
- These leads get prioritized in outreach order, not a different flow
- If not relevant: skip this section entirely, don't force it

NO other sections beyond these {{total_sections}}. No infrastructure, no timelines, no KPIs, no 'what we need from you'.
Those live in follow-up tasks and the kickoff email.
- Any missing assets from the onboarding form
- Brand guidelines or messaging to avoid
