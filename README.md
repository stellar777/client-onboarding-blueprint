# Client Onboarding Blueprint

A reference implementation of a fully automated B2B agency onboarding pipeline. Form comes in → database → 12-step pipeline → CRM → team notifications. Built for agencies running cold outbound that want to stop doing onboarding by hand.

**What you get**

- A 12-step pipeline that runs in 5-10 minutes per new client
- Form capture (Tally by default; swappable)
- Automated intelligence gathering: LinkedIn scrape, website audit, social proof, news, competitors
- LLM-generated offers, 9-section campaign plan, kickoff email
- CRM tasks + strategy docs auto-created (ClickUp by default; swappable)
- Team notifications via Discord webhook (swappable)

**What this is not**

- Not a framework or SaaS. It's a reference repo. Fork it, read the code, rewrite what doesn't fit your stack.
- Not a full agency-in-a-box. Scope is onboarding only. Campaign execution, reply handling, reporting are out of scope.
- Not opinionated about your stack. Every integration lives in its own folder so you can swap a folder without rewriting the rest.

## Quick start

1. Clone this repo.
2. Read [`SETUP.md`](./SETUP.md) — that's the directive. Everything you need is there.
3. Fork, customize, ship.

## Architecture at a glance

```
form_capture/  ──▶  schema.sql (DB)  ──▶  pipeline/  ──▶  crm/  ──▶  notifications/
     1                    2                   3             4             5
```

Top-level folders mirror the data flow. Each is a swap boundary — replace one folder to swap one concern.

| Folder | Default | Swap to… |
|---|---|---|
| `form_capture/` | Tally webhook | GoHighLevel, Typeform, Jotform, HubSpot forms |
| `pipeline/` | 12 steps; Anthropic LLM | Different step order / different LLM |
| `crm/` | ClickUp | Notion, Asana, Monday, Linear, HubSpot |
| `notifications/` | Discord webhook | Slack, email, SMS, custom webhook |
| DB (Supabase) | Supabase Postgres | Any Postgres, Airtable, MySQL, MongoDB |

## Dry-run without wiring anything

```bash
python3 pipeline/orchestrate.py --client-id test --dry-run --from-json examples/sample_client_context.json
```

Runs the whole pipeline using a sample client context. No DB, no API calls, no credentials needed.

## License

MIT. Do whatever you want with it.
