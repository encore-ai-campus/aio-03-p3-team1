-- Already present in Supabase (created outside this repo); recorded so a fresh database matches.
create index if not exists notices_dataset_deadline_idx
    on public.notices (dataset_version_id, deadline);
