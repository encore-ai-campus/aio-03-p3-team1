alter table public.notices
    add column agency text,
    add column application_period text,
    add column documents jsonb not null default '[]'::jsonb
        check (jsonb_typeof(documents) = 'array');
