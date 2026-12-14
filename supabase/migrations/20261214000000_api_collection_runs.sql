-- public.notice already exists in Supabase (bulk-loaded on 2026-12-13 outside this repo).
-- This records its shape so a fresh database matches; it does nothing where the table exists.
create table if not exists public.notice (
    source text not null check (source in ('gov24', 'bizinfo')),
    source_id text not null,
    title text not null,
    agency text,
    agency_type text,
    target text,
    region text,
    category text,
    summary text,
    apply_method text,
    deadline_type text,
    deadline_text text,
    deadline_end date,
    conditions jsonb,
    url text,
    updated_at timestamptz,
    data_as_of timestamptz not null,
    primary key (source, source_id)
);
create index if not exists notice_region_idx on public.notice (region);
create index if not exists notice_target_idx on public.notice (target);
create index if not exists notice_agency_type_idx on public.notice (agency_type);
alter table public.notice enable row level security;
revoke all privileges on table public.notice from public, anon, authenticated;

-- Allow collection runs started from the API (POST /api/v1/collections),
-- not only from GitHub Actions.
alter table public.collection_runs
    add column trigger text not null default 'github_actions'
        check (trigger in ('github_actions', 'api')),
    alter column github_run_id drop not null,
    alter column github_run_attempt drop not null,
    add check ((github_run_id is null) = (github_run_attempt is null)),
    add check (trigger = 'api' or github_run_id is not null);

-- Consultations search public.notice. Rows loaded without a recorded collection run
-- have no dataset version, so a search may succeed with dataset_version_id null.
do $$
declare
    constraint_name text;
begin
    for constraint_name in
        select conname from pg_constraint
         where conrelid = 'public.consultation_sources'::regclass
           and contype = 'c'
           and pg_get_constraintdef(oid) like '%dataset_version_id%'
    loop
        execute format('alter table public.consultation_sources drop constraint %I', constraint_name);
    end loop;
end $$;

alter table public.consultation_sources
    add constraint consultation_sources_unavailable_check
        check ((search_status = 'unavailable') = (freshness = 'unavailable')),
    add constraint consultation_sources_verified_version_check
        check (freshness <> 'latest_verified' or dataset_version_id is not null);
