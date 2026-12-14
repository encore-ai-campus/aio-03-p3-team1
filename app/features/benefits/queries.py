READ_ONLY = "set transaction isolation level repeatable read read only"


def _official_url(source_column: str, url_column: str) -> str:
    return f"""
        (({source_column} = 'gov24' and {url_column} ~* '^https?://((www|plus)[.])?gov[.]kr([/?#]|$)')
          or ({source_column} = 'bizinfo' and {url_column} ~* '^https?://(www[.])?bizinfo[.]go[.]kr([/?#]|$)'))
    """


SOURCE_SNAPSHOTS = """
    select requested.source, published.id as dataset_version_id, published.published_at,
           completed.id as latest_run_id, completed.status as latest_status, completed.error_code
      from unnest(%s::text[]) with ordinality as requested(source, source_position)
      left join lateral (
          select id, published_at
            from public.collection_source_runs
           where source = requested.source and status = 'succeeded' and published_at is not null
           order by published_at desc, id desc
           limit 1
      ) as published on true
      left join lateral (
          select id, status, error_code
            from public.collection_source_runs
           where source = requested.source and finished_at is not null
           order by finished_at desc, id desc
           limit 1
      ) as completed on true
     order by requested.source_position
"""

NOTICE_FIELDS = """
    notice.external_id, notice.title, notice.source_url, notice.agency,
    notice.summary_text as summary, notice.target_text as target, notice.category,
    notice.region, notice.application_period, notice.deadline as application_deadline,
    notice.source_updated_at, notice.documents, notice.criteria,
    (notice.is_closed or coalesce(notice.deadline < (current_timestamp at time zone 'Asia/Seoul')::date, false)) as is_closed,
    null::text as agency_type, null::text as apply_method, null::text as deadline_type
"""

PUBLISHED_NOTICES = f"""
    select selected.source, null::timestamptz as published_at, false as archived, {NOTICE_FIELDS}
      from unnest(%s::uuid[], %s::text[]) as selected(dataset_version_id, source)
      join public.notices as notice using (dataset_version_id)
     where {_official_url('selected.source', 'notice.source_url')}
"""

PUBLISHED_DETAILS = f"""
    select run.source, run.published_at, run.id <> %s::uuid as archived, {NOTICE_FIELDS}
      from public.notices as notice
      join public.collection_source_runs as run on run.id = notice.dataset_version_id
     where run.source = %s and run.status = 'succeeded' and run.published_at is not null
       and notice.external_id = %s
       and {_official_url('run.source', 'notice.source_url')}
     order by run.published_at desc, run.id desc
     limit 1
"""

IMPORTED_TABLE_EXISTS = "select to_regclass('public.notice') is not null as table_exists"

IMPORTED_SOURCE_FILTER = """
    imported.source = any(%s::text[]) and
""" + _official_url("imported.source", "imported.url")

IMPORTED_SNAPSHOTS = f"""
    select imported.source, max(imported.data_as_of)::timestamptz as published_at
      from public.notice as imported
     where {IMPORTED_SOURCE_FILTER}
     group by imported.source
"""

IMPORTED_NOTICES = f"""
    select distinct on (imported.source, imported.source_id)
           imported.source, imported.data_as_of::timestamptz as published_at, false as archived,
           imported.source_id::text as external_id, imported.title, imported.url as source_url,
           imported.agency, imported.summary, imported.target, imported.category, imported.region,
           imported.deadline_text as application_period, imported.deadline_end as application_deadline,
           imported.updated_at as source_updated_at, '[]'::jsonb as documents, '{{}}'::jsonb as criteria,
           coalesce(imported.deadline_end < (current_timestamp at time zone 'Asia/Seoul')::date, false) as is_closed,
           imported.agency_type, imported.apply_method, imported.deadline_type
      from public.notice as imported
     where {IMPORTED_SOURCE_FILTER}
     order by imported.source, imported.source_id, imported.data_as_of desc, imported.updated_at desc nulls last
"""

NOTICE_FILTERS = """
    where (%s::text is null or selected.category = %s)
      and (%s::text is null or strpos(lower(concat_ws(' ', selected.title, selected.category,
                  selected.summary, selected.target, selected.region, selected.agency)), lower(%s)) > 0)
"""

SORT_SQL = {
    "deadline": "selected.is_closed, selected.application_deadline asc nulls last, selected.title, selected.source, selected.external_id",
    "name": "selected.title, selected.source, selected.external_id",
}
