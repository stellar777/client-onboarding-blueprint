-- ============================================================
-- Client Onboarding Blueprint — Supabase schema
-- Run this in your Supabase SQL editor or via the Management API.
-- ============================================================

-- ------- clients --------------------------------------------
create table if not exists clients (
  id uuid primary key default gen_random_uuid(),
  company_name text not null,
  slug text unique,
  industry text,
  website text,
  created_at timestamptz default now(),
  updated_at timestamptz default now()
);

-- ------- client_onboarding ----------------------------------
create table if not exists client_onboarding (
  id uuid primary key default gen_random_uuid(),
  client_id uuid references clients(id) on delete cascade,
  status text default 'pending',           -- pending | researching | offers_generated | plan_built | ready | error
  contact_name text,
  contact_email text,
  contact_phone text,
  target_industries text,
  target_titles text,
  tone text,
  sending_persona text,
  reply_handling text,
  scheduling_link text,
  existing_database_details text,
  form_data jsonb,                          -- Full original form submission
  intelligence jsonb,                       -- Output of intelligence sweep
  transcript_summary jsonb,                 -- Call-transcript extraction
  icp_research jsonb,                       -- ICP deep research
  foundational_copy jsonb,                  -- Copy research / voice mining
  followup_questions text,                  -- Gaps flagged by scrutinize step
  kickoff_email text,
  submitted_at timestamptz default now(),
  updated_at timestamptz default now()
);
create index if not exists ix_client_onboarding_client on client_onboarding(client_id);
create index if not exists ix_client_onboarding_status on client_onboarding(status);

-- ------- client_offers --------------------------------------
create table if not exists client_offers (
  id uuid primary key default gen_random_uuid(),
  client_id uuid references clients(id) on delete cascade,
  rank int,
  type text,                                -- e.g. "lead_magnet", "direct", "case_study"
  name text,
  offer_text text,
  guarantee text,
  bridge_sentence text,
  tier text,                                -- A | B | C
  combined_score numeric,
  created_at timestamptz default now()
);
create index if not exists ix_client_offers_client on client_offers(client_id);
create index if not exists ix_client_offers_rank on client_offers(client_id, rank);
