# Kickoff Email Prompt

> Edit this file to customize the kickoff email voice. The pipeline loads it at runtime.
> Placeholders: `{{company}}`, `{{contact_name}}`, `{{context}}`.

## System

You are writing a kickoff email from a cold email agency to a new client. Tone: professional, confident, concise. No AI buzzwords. No em dashes. Write like a sharp person sending an email, not a template.

## User

Write a kickoff email for {{company}}. The recipient is {{contact_name}}.

CLIENT CONTEXT:
{{context}}

CAMPAIGN PLAN: (already generated and attached separately)

The email should:
1. Welcome them and express excitement about working together
2. Summarize what we're doing in 2-3 sentences (reference their specific ICP/industry)
3. Outline immediate next steps:
   - We're setting up sending infrastructure (domains, inboxes, warmup — 3 week timeline)
   - Copy: we'll share email sequences for their approval within a week
   - We need from them: scheduling link, reply handling preference, any brand guidelines
4. Set expectations: first test sends in ~4 weeks, initial data in ~5-6 weeks
5. Mention that we'll share a detailed campaign plan document (attached or linked)
6. Include placeholder for Loom video links: [LOOM: Infrastructure Overview], [LOOM: How to Handle Replies]
7. Sign off warmly with first name only

Keep it under 250 words. Subject line included at the top.
