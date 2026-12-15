import re

from app.core.database import Database
from app.core.regions import eligible_notice_regions
from app.features.benefits.matching import (
    assess_conditions, condition_location, eligibility_gap_checks, location_rank_token, notice_requirement_checks, verdict_of,
)
from app.features.benefits.recommend import (
    PERSONAL_TARGETS, Recommendation, merge_recommendation_checks, plan_recommendation,
    recommendation_reasons, relevance_score,
)
from app.features.benefits.queries import (
    IMPORTED_NOTICES,
    IMPORTED_SNAPSHOTS,
    IMPORTED_TABLE_EXISTS,
    NOTICE_FILTERS,
    NOTICE_TEXT,
    READ_ONLY,
    SORT_SQL,
    consultation_search_terms,
    SOURCE_SNAPSHOTS,
    KEYWORD_FILTER,
)
from app.features.benefits.schemas import (
    KIND_BY_SOURCE,
    BenefitItem,
    BenefitPage,
    BenefitSort,
    make_benefit_id,
    parse_benefit_id,
)
from app.features.consultations.schemas import ConfirmedConditions, Freshness, Source, SourceResult, Verdict
from app.features.benefits.hybrid import HybridSearch, keyword_match, row_key


# Recommendations list matching notices first.
VERDICT_RANK = {"match": 0, "needs_review": 1, "not_match": 2}
PUBLIC_ERROR_CODE = re.compile(r"[A-Z][A-Z0-9_]{0,47}")


def _has_imported_notices(connection) -> bool:
    return connection.execute(IMPORTED_TABLE_EXISTS).fetchone()["table_exists"]


def _freshness(snapshot: dict) -> Freshness:
    if snapshot["published_at"] is None:
        return "unavailable"
    return "previous" if snapshot["latest_status"] == "failed" else "latest_verified"


def _source_result(snapshot: dict, count: int) -> SourceResult:
    freshness = _freshness(snapshot)
    error_code = None
    if snapshot["latest_status"] == "failed":
        raw_code = snapshot["error_code"]
        error_code = raw_code if isinstance(raw_code, str) and PUBLIC_ERROR_CODE.fullmatch(raw_code) else "COLLECTION_FAILED"
    if freshness == "unavailable":
        return SourceResult(
            source=snapshot["source"], search_status="unavailable", candidate_count=0,
            freshness=freshness, error_code=error_code or "DATA_NOT_COLLECTED",
        )
    return SourceResult(
        source=snapshot["source"], search_status="ok" if count else "empty", candidate_count=count,
        dataset_version_id=snapshot["dataset_version_id"], collected_at=snapshot["published_at"],
        freshness=freshness, error_code=error_code,
    )


def _benefit(
    row: dict, snapshot: dict, conditions: ConfirmedConditions | None, plan: Recommendation | None = None,
    query: str | None = None,
) -> BenefitItem:
    source = row["source"]
    criteria = row["criteria"]
    verdict, checks = assess_conditions(source, criteria if isinstance(criteria, (dict, list)) else {}, conditions)
    checks.extend(notice_requirement_checks(row, conditions))
    checks.extend(eligibility_gap_checks(row, conditions))
    verdict = verdict_of(checks)
    if plan is not None:
        # Add what the recommendation itself checked (region, target) to the notice's own checks.
        checks = merge_recommendation_checks(plan, row, checks)
    freshness = "previous" if row.get("archived", False) else _freshness(snapshot)
    return BenefitItem(
        **row,
        benefit_id=make_benefit_id(source, row["external_id"]), kind=KIND_BY_SOURCE[source],
        collected_at=row.get("published_at") or snapshot["published_at"],
        freshness=freshness, verdict=verdict, checks=checks,
        recommendation_reasons=recommendation_reasons(plan, row, query, checks) if plan else [],
    )


class PostgresBenefitCatalog:
    def __init__(self, database: Database, hybrid: HybridSearch | None = None):
        self._database = database
        self._hybrid = hybrid

    def search(
        self, *, source: Source | None = None, query: str | None = None, category: str | None = None,
        sort: BenefitSort = "deadline", page: int = 1, page_size: int = 20,
        conditions: ConfirmedConditions | None = None, verdict: Verdict | None = None,
        restrict_region: bool = False, recommend: bool = False,
    ) -> BenefitPage:
        sources = [source] if source else list(KIND_BY_SOURCE)
        offset = (page - 1) * page_size
        counts: dict[Source, int] = {}
        items = []
        plan: Recommendation | None = None
        hybrid_matches = None
        with self._database.connection() as connection:
            connection.execute(READ_ONLY)
            snapshots = {row["source"]: row for row in connection.execute(SOURCE_SNAPSHOTS, (sources,)).fetchall()}
            # Notices are read only from public.notice, which both the bulk load and the
            # collection API write to. Collection runs still give each source its status.
            queries = []
            params = []
            if snapshots and _has_imported_notices(connection):
                imported = connection.execute(IMPORTED_SNAPSHOTS, (list(snapshots),)).fetchall()
                for row in imported:
                    snapshots[row["source"]]["published_at"] = row["published_at"]
                if imported:
                    queries.append(IMPORTED_NOTICES)
                    params.append([row["source"] for row in imported])

            # Imported notices have no structured criteria, so their verdict is always needs_review.
            # A logged-in "match" filter judges every candidate the way recommendations do.
            match_filter = verdict == "match" and bool(source and conditions)
            imported_only_excluded = verdict not in (None, "needs_review") and not match_filter
            if queries and not imported_only_excluded:
                category = (category or "").strip() or None
                query = (query or "").strip() or None
                terms = None
                if query is not None:
                    terms = consultation_search_terms(query) if restrict_region else [query]
                params.extend((category, category, terms, terms))
                union = " union all ".join(f"({query_sql})" for query_sql in queries)
                notices = f"from ({union}) as selected {NOTICE_FILTERS}"
                location = condition_location(source, conditions) if restrict_region and source else None
                if location and location.strip():
                    regions = connection.execute(
                        "select distinct region from public.notice where region is not null",
                    ).fetchall()
                    allowed = eligible_notice_regions(location, (row["region"] for row in regions))
                    notices += " and selected.region = any(%s::text[])"
                    params.append(allowed)
                if (recommend or match_filter) and source and conditions:
                    regions = connection.execute(
                        "select distinct region from public.notice where region is not null",
                    ).fetchall()
                    plan = plan_recommendation(source, conditions, (row["region"] for row in regions))
                    notices += " and not selected.is_closed"
                    if plan.allowed_regions is not None:
                        notices += " and (selected.region is null or selected.region = any(%s::text[]))"
                        params.append(plan.allowed_regions)
                    if plan.personal_target:
                        notices += (
                            " and exists (select 1 from unnest(%s::text[]) as wanted(target)"
                            " where strpos(coalesce(selected.target, ''), wanted.target) > 0)"
                        )
                        params.append(list(PERSONAL_TARGETS))
                    if plan.age is not None:
                        # Leave out notices whose support-condition age range excludes the user.
                        notices += (
                            " and not exists (select 1 from jsonb_array_elements_text("
                            "case when jsonb_typeof(selected.criteria) = 'array' then selected.criteria else '[]'::jsonb end"
                            ") as code(value) where (starts_with(code.value, 'JA0110=') and split_part(code.value, '=', 2)::int > %s)"
                            " or (starts_with(code.value, 'JA0111=') and split_part(code.value, '=', 2)::int < %s))"
                        )
                        params.extend((plan.age, plan.age))
                order_by = SORT_SQL.get(sort, SORT_SQL["deadline"])
                locality = location_rank_token(source, conditions) if source and sort == "match" else None
                sort_params = ()
                if locality:
                    order_by = f"(strpos(coalesce(selected.region, ''), %s) > 0) desc, {order_by}"
                    sort_params = (locality,)
                if plan is not None and recommend:
                    # Nearest deadline first (no deadline last), then 시군구 > 시도 > 전국·지역 없음, then keywords.
                    order_by = (
                        "selected.application_deadline asc nulls last,"
                        " case when selected.region = any(%s::text[]) then 0"
                        " when selected.region = any(%s::text[]) then 1 else 2 end,"
                        " (select count(*) from unnest(%s::text[]) as keyword(word)"
                        " where strpos(lower(concat_ws(' ', selected.title, selected.summary, selected.category)),"
                        " lower(keyword.word)) > 0) desc,"
                        f" {SORT_SQL['deadline']}"
                    )
                    sort_params = (plan.local_regions, plan.province_regions, plan.keywords)
                elif terms and len(terms) > 1:
                    order_by = f"selected.is_closed, (strpos({NOTICE_TEXT}, lower(%s)) > 0) desc, {order_by}"
                    sort_params = (query, *sort_params)
                if self._hybrid and query and (restrict_region or (recommend and conditions)):
                    vector_params = [*params[:3], None, None, *params[5:]]
                    hybrid_matches = self._hybrid.lookup(
                        connection, query, f"select selected.* {notices}", vector_params,
                    )
                    if hybrid_matches and hybrid_matches.semantic:
                        notices = notices.replace(
                            KEYWORD_FILTER,
                            f"({KEYWORD_FILTER} or selected.source || ':' || selected.external_id = any(%s::text[]))",
                        )
                        params.insert(5, list(hybrid_matches.semantic))
                select = f"select selected.* {notices} order by {order_by}"
                counts = {
                    row["source"]: row["count"] for row in connection.execute(
                        f"select selected.source, count(*) {notices} group by selected.source", params,
                    ).fetchall()
                }
                if plan is None and (restrict_region or hybrid_matches is not None):
                    plan = plan_recommendation(source, conditions or ConfirmedConditions(), []) if source else Recommendation(source="gov24")
                    # Region filtering was already applied above using actual notice regions.
                if plan is None:
                    rows = connection.execute(select + " limit %s offset %s", (*params, *sort_params, page_size, offset)).fetchall()
                    items = [_benefit(row, snapshots[row["source"]], conditions, plan) for row in rows]
                else:
                    # Verdicts are computed in Python, so judge every candidate (about a thousand at most),
                    # put matches first while keeping the SQL order within each verdict, then paginate.
                    rows = connection.execute(select, (*params, *sort_params)).fetchall()
                    pairs = [
                        (row, _benefit(row, snapshots[row["source"]], conditions, plan, query))
                        for row in rows if not restrict_region or not row["is_closed"]
                    ]
                    pairs = [(row, item) for row, item in pairs if item.verdict != "not_match"]
                    if sort == "match" or recommend:
                        pairs.sort(key=lambda pair: (-relevance_score(plan, pair[0], query), VERDICT_RANK[pair[1].verdict]))
                        if hybrid_matches is not None:
                            scores = hybrid_matches.scores([row for row, _ in pairs], query)
                            pairs.sort(key=lambda pair: (-scores.get(row_key(pair[0]), 0), VERDICT_RANK[pair[1].verdict]))
                    if hybrid_matches is not None:
                        for row, item in pairs:
                            if row_key(row) in hybrid_matches.semantic and not keyword_match(row, query):
                                item.recommendation_reasons.insert(0, "질문의 의미와 공고 제목·요약이 비슷해 찾은 후보예요.")
                    judged = [item for _, item in pairs]
                    if verdict is not None:
                        judged = [item for item in judged if item.verdict == verdict]
                    counts = {}
                    for item in judged:
                        counts[item.source] = counts.get(item.source, 0) + 1
                    items = judged[offset:offset + page_size]
        return BenefitPage(
            items=items, total=sum(counts.values()), page=page, page_size=page_size,
            sources=[_source_result(snapshot, counts.get(src, 0)).model_copy(update={
                "recommended_count": sum(item.source == src and item.verdict == "match" for item in judged) if plan is not None else 0,
                "review_count": sum(item.source == src and item.verdict == "needs_review" for item in judged) if plan is not None else counts.get(src, 0),
            }) for src, snapshot in snapshots.items()],
            latest_source_runs={src: snapshot["latest_run_id"] for src, snapshot in snapshots.items() if snapshot["latest_run_id"]},
            recommended_count=sum(item.verdict == "match" for item in judged) if plan is not None else 0,
            review_count=sum(item.verdict == "needs_review" for item in judged) if plan is not None else sum(counts.values()),
            retrieval_mode="hybrid" if hybrid_matches is not None else "keyword",
        )

    def get(self, benefit_id: str, conditions: ConfirmedConditions | None = None) -> BenefitItem | None:
        parsed = parse_benefit_id(benefit_id)
        if parsed is None:
            return None
        source, external_id = parsed
        with self._database.connection() as connection:
            connection.execute(READ_ONLY)
            snapshot = connection.execute(SOURCE_SNAPSHOTS, ([source],)).fetchone()
            if _has_imported_notices(connection):
                row = connection.execute(
                    f"select * from ({IMPORTED_NOTICES}) as selected where selected.external_id = %s",
                    ([source], external_id),
                ).fetchone()
                if row is not None:
                    snapshot["published_at"] = row["published_at"]
                    return _benefit(row, snapshot, conditions)
        return None
