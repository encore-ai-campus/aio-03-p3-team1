import re


READ_ONLY = "set transaction isolation level repeatable read read only"

GENERIC_SEARCH_WORDS = {
    "지원", "지원금", "지원사업", "혜택", "공고", "신청", "사업", "정책", "정보",
    "부담", "필요", "추천", "도움",
}
TOPIC_SYNONYMS = {
    "구직": ("취업", "일자리", "면접", "직업훈련", "직업 훈련", "취업준비", "구직활동"),
    "취업": ("구직", "일자리", "면접", "직업훈련", "직업 훈련"),
    "장학": ("장학금", "학자금", "등록금"),
}


def consultation_search_terms(query: str) -> list[str]:
    words = re.findall(r"[0-9A-Za-z가-힣]{2,}", query)
    meaningful = [word for word in words if word not in GENERIC_SEARCH_WORDS]
    related = [term for topic, terms in TOPIC_SYNONYMS.items() if topic in meaningful for term in terms]
    return list(dict.fromkeys([query, *meaningful, *related]))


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
           imported.updated_at as source_updated_at, coalesce(imported.documents, '[]'::jsonb) as documents, imported.apply_url, coalesce(imported.conditions, '{{}}'::jsonb) as criteria,
           coalesce(imported.deadline_end < (current_timestamp at time zone 'Asia/Seoul')::date, false) as is_closed,
           imported.agency_type, imported.apply_method, imported.deadline_type
      from public.notice as imported
     where {IMPORTED_SOURCE_FILTER}
     order by imported.source, imported.source_id, imported.data_as_of desc, imported.updated_at desc nulls last
"""

NOTICE_TEXT = """lower(concat_ws(' ', selected.title, selected.category, selected.summary,
                                selected.target, selected.region, selected.agency))"""
KEYWORD_FILTER = f"""(%s::text[] is null or exists (
          select 1 from unnest(%s::text[]) as keyword(term)
           where strpos({NOTICE_TEXT}, lower(keyword.term)) > 0
      ))"""
NOTICE_FILTERS = f"""
    where (%s::text is null or selected.category = %s)
      and {KEYWORD_FILTER}
"""

SORT_SQL = {
    "deadline": "selected.is_closed, selected.application_deadline asc nulls last, selected.title, selected.source, selected.external_id",
    "name": "selected.title, selected.source, selected.external_id",
}
