create table public.user_benefit_conditions (
    user_id uuid primary key references auth.users (id) on delete cascade,
    conditions jsonb not null default '{}'::jsonb check (jsonb_typeof(conditions) = 'object')
);

create table public.user_benefit_states (
    user_id uuid not null references auth.users (id) on delete cascade,
    -- A stable catalog ID is independent of a particular collection snapshot.
    benefit_id text not null check (length(benefit_id) between 1 and 1024 and benefit_id ~ '^[A-Za-z0-9._:-]+$'),
    saved boolean not null default false,
    planned boolean not null default false,
    document_checks jsonb not null default '{}'::jsonb check (jsonb_typeof(document_checks) = 'object'),
    updated_at timestamptz not null default now(),
    primary key (user_id, benefit_id)
);

alter table public.user_benefit_conditions enable row level security;
alter table public.user_benefit_states enable row level security;

revoke all privileges on table public.user_benefit_conditions, public.user_benefit_states
from public, anon, authenticated;
