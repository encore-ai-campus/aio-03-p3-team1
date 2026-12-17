create table public.consultation_chat_turns (
    id uuid primary key,
    user_id uuid not null references auth.users (id) on delete cascade,
    context jsonb not null check (jsonb_typeof(context) = 'object')
);

alter table public.consultation_chat_turns enable row level security;
revoke all privileges on table public.consultation_chat_turns from public, anon, authenticated;
