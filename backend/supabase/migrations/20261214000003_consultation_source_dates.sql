alter table public.consultation_sources
    add column collected_at timestamptz,
    drop constraint consultation_sources_check1,
    drop constraint consultation_sources_check2,
    add constraint consultation_sources_has_data_check
        check (((dataset_version_id is null) and (collected_at is null)) = (freshness = 'unavailable')),
    add constraint consultation_sources_search_data_check
        check (search_status = 'unavailable' or dataset_version_id is not null or collected_at is not null);
