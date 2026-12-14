-- Allow collection runs started from the API (POST /api/v1/collections),
-- not only from GitHub Actions.
alter table public.collection_runs
    add column trigger text not null default 'github_actions'
        check (trigger in ('github_actions', 'api')),
    alter column github_run_id drop not null,
    alter column github_run_attempt drop not null,
    add check ((github_run_id is null) = (github_run_attempt is null)),
    add check (trigger = 'api' or github_run_id is not null);

-- Search reads the newest published snapshot per source.
create index notices_dataset_deadline_idx
    on public.notices (dataset_version_id, deadline);
