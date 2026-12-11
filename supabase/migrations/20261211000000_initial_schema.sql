create table public.collection_runs (
    id uuid primary key default gen_random_uuid(),
    github_run_id bigint not null check (github_run_id > 0),
    github_run_attempt integer not null check (github_run_attempt > 0),
    status text not null default 'running'
        check (status in ('running', 'succeeded', 'partial', 'failed')),
    started_at timestamptz not null default now(),
    finished_at timestamptz,
    unique (github_run_id, github_run_attempt),
    check ((status = 'running') = (finished_at is null)),
    check (finished_at >= started_at)
);

create table public.collection_source_runs (
    id uuid primary key default gen_random_uuid(),
    collection_run_id uuid not null references public.collection_runs (id),
    source text not null check (source in ('gov24', 'bizinfo')),
    status text not null default 'running'
        check (status in ('running', 'succeeded', 'failed')),
    started_at timestamptz not null default now(),
    finished_at timestamptz,
    published_at timestamptz,
    notice_count integer not null default 0 check (notice_count >= 0),
    error_code text,
    unique (collection_run_id, source),
    unique (id, source),
    check ((status = 'running') = (finished_at is null)),
    check ((status = 'succeeded') = (published_at is not null)),
    check (finished_at >= started_at),
    check (published_at between started_at and finished_at)
);

create table public.collection_attempts (
    source_run_id uuid not null references public.collection_source_runs (id),
    attempt_no smallint not null check (attempt_no between 1 and 3),
    fetch_status text check (fetch_status in ('succeeded', 'failed')),
    validation_status text check (validation_status in ('passed', 'failed', 'skipped')),
    started_at timestamptz not null default now(),
    finished_at timestamptz,
    error_code text,
    primary key (source_run_id, attempt_no),
    check ((finished_at is null) = (fetch_status is null)),
    check ((finished_at is null) = (validation_status is null)),
    check (
        fetch_status is null
        or (fetch_status = 'failed' and validation_status = 'skipped')
        or (fetch_status = 'succeeded' and validation_status in ('passed', 'failed'))
    ),
    check (finished_at >= started_at)
);

-- Publication writes the snapshot and marks its source run succeeded atomically.
-- Read queries should select only published source runs before searching notices.
create table public.notices (
    dataset_version_id uuid not null references public.collection_source_runs (id),
    external_id text not null,
    title text not null,
    source_url text not null,
    target_text text,
    summary_text text,
    region text,
    category text,
    deadline date,
    source_updated_at timestamptz,
    criteria jsonb not null default '{}'::jsonb check (jsonb_typeof(criteria) = 'object'),
    is_closed boolean not null default false,
    primary key (dataset_version_id, external_id)
);

create table public.consultations (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references auth.users (id) on delete cascade,
    status text not null default 'running'
        check (status in ('running', 'completed', 'partial', 'failed')),
    answer_mode text check (answer_mode in ('rag', 'template')),
    started_at timestamptz not null default now(),
    finished_at timestamptz,
    error_code text,
    check ((status = 'running') = (finished_at is null)),
    check ((status in ('completed', 'partial')) = (answer_mode is not null)),
    check (finished_at >= started_at)
);

create table public.consultation_sources (
    consultation_id uuid not null references public.consultations (id) on delete cascade,
    source text not null check (source in ('gov24', 'bizinfo')),
    dataset_version_id uuid,
    latest_completed_source_run_id uuid,
    search_status text not null check (search_status in ('ok', 'empty', 'unavailable')),
    freshness text not null check (freshness in ('latest_verified', 'previous', 'unavailable')),
    candidate_count integer not null default 0 check (candidate_count >= 0),
    error_code text,
    primary key (consultation_id, source),
    foreign key (dataset_version_id, source)
        references public.collection_source_runs (id, source),
    foreign key (latest_completed_source_run_id, source)
        references public.collection_source_runs (id, source),
    check ((search_status = 'ok') = (candidate_count > 0)),
    check ((dataset_version_id is null) = (freshness = 'unavailable')),
    check (search_status = 'unavailable' or dataset_version_id is not null)
);

create table public.consultation_steps (
    id uuid primary key default gen_random_uuid(),
    consultation_id uuid not null references public.consultations (id) on delete cascade,
    node text not null check (node in ('PLAN', 'PERSONAL', 'BUSINESS', 'VERIFY', 'RESPONSE')),
    status text not null default 'running'
        check (status in ('running', 'succeeded', 'failed', 'fallback')),
    started_at timestamptz not null default now(),
    finished_at timestamptz,
    error_code text,
    summary jsonb not null default '{}'::jsonb check (jsonb_typeof(summary) = 'object'),
    unique (consultation_id, node),
    check ((status = 'running') = (finished_at is null)),
    check (finished_at >= started_at)
);

create index collection_source_runs_latest_published_idx
    on public.collection_source_runs (source, published_at desc)
    where published_at is not null;

create index collection_source_runs_latest_completed_idx
    on public.collection_source_runs (source, finished_at desc)
    where finished_at is not null;

create index consultations_user_id_idx on public.consultations (user_id, id);
create index consultation_steps_timeline_idx
    on public.consultation_steps (consultation_id, started_at, id);

-- Browser roles do not access these backend tables directly.
alter table public.collection_runs enable row level security;
alter table public.collection_source_runs enable row level security;
alter table public.collection_attempts enable row level security;
alter table public.notices enable row level security;
alter table public.consultations enable row level security;
alter table public.consultation_sources enable row level security;
alter table public.consultation_steps enable row level security;

revoke all privileges on table
    public.collection_runs,
    public.collection_source_runs,
    public.collection_attempts,
    public.notices,
    public.consultations,
    public.consultation_sources,
    public.consultation_steps
from public, anon, authenticated;
