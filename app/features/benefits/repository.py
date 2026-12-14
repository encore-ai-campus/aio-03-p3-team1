import re
from collections import Counter

from app.core.database import Database
from app.features.benefits.matching import assess_conditions, location_rank_token
from app.features.benefits.queries import (
    IMPORTED_NOTICES,
    IMPORTED_SNAPSHOTS,
    IMPORTED_TABLE_EXISTS,
    NOTICE_FILTERS,
    PUBLISHED_DETAILS,
    PUBLISHED_NOTICES,
    READ_ONLY,
    SORT_SQL,
    SOURCE_SNAPSHOTS,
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


def _benefit(row: dict, snapshot: dict, conditions: ConfirmedConditions | None) -> BenefitItem:
    source = row["source"]
    criteria = row["criteria"]
    verdict, checks = assess_conditions(source, criteria if isinstance(criteria, dict) else {}, conditions)
    freshness = "previous" if row.get("archived", False) else _freshness(snapshot)
    return BenefitItem(
        **row,
        benefit_id=make_benefit_id(source, row["external_id"]), kind=KIND_BY_SOURCE[source],
        collected_at=row.get("published_at") or snapshot["published_at"],
        freshness=freshness, verdict=verdict, checks=checks,
    )


class PostgresBenefitCatalog:
    def __init__(self, database: Database):
        self._database = database

    def search(
        self, *, source: Source | None = None, query: str | None = None, category: str | None = None,
        sort: BenefitSort = "deadline", page: int = 1, page_size: int = 20,
        conditions: ConfirmedConditions | None = None, verdict: Verdict | None = None,
    ) -> BenefitPage:
        sources = [source] if source else list(KIND_BY_SOURCE)
        offset = (page - 1) * page_size
        counts: dict[Source, int] = {}
        items = []
        with self._database.connection() as connection:
            connection.execute(READ_ONLY)
            snapshots = {row["source"]: row for row in connection.execute(SOURCE_SNAPSHOTS, (sources,)).fetchall()}
            published = [row for row in snapshots.values() if row["dataset_version_id"] is not None]
            missing_sources = [src for src, row in snapshots.items() if row["dataset_version_id"] is None]
            queries = []
            params = []
            if published:
                queries.append(PUBLISHED_NOTICES)
                params.extend(([row["dataset_version_id"] for row in published], [row["source"] for row in published]))
            if missing_sources and _has_imported_notices(connection):
                imported = connection.execute(IMPORTED_SNAPSHOTS, (missing_sources,)).fetchall()
                for row in imported:
                    snapshots[row["source"]]["published_at"] = row["published_at"]
                if imported:
                    queries.append(IMPORTED_NOTICES)
                    params.append([row["source"] for row in imported])

            # Imported notices have no structured criteria, so their verdict is always needs_review.
            imported_only_excluded = not published and verdict not in (None, "needs_review")
            if queries and not imported_only_excluded:
                category = (category or "").strip() or None
                query = (query or "").strip() or None
                params.extend((category, category, query, query))
                union = " union all ".join(f"({query_sql})" for query_sql in queries)
                notices = f"from ({union}) as selected {NOTICE_FILTERS}"
                order_by = SORT_SQL.get(sort, SORT_SQL["deadline"])
                locality = location_rank_token(source, conditions) if source and sort == "match" else None
                sort_params = ()
                if locality:
                    order_by = f"(strpos(coalesce(selected.region, ''), %s) > 0) desc, {order_by}"
                    sort_params = (locality,)
                select = f"select selected.* {notices} order by {order_by}"
                if published and (sort == "match" or verdict is not None):
                    rows = connection.execute(select, (*params, *sort_params)).fetchall()
                    items = [_benefit(row, snapshots[row["source"]], conditions) for row in rows]
                    if verdict is not None:
                        items = [item for item in items if item.verdict == verdict]
                    if sort == "match":
                        items.sort(key=lambda item: VERDICT_RANK[item.verdict])
                    counts = dict(Counter(item.source for item in items))
                    items = items[offset:offset + page_size]
                else:
                    counts = {
                        row["source"]: row["count"] for row in connection.execute(
                            f"select selected.source, count(*) {notices} group by selected.source", params,
                        ).fetchall()
                    }
                    rows = connection.execute(select + " limit %s offset %s", (*params, *sort_params, page_size, offset)).fetchall()
                    items = [_benefit(row, snapshots[row["source"]], conditions) for row in rows]
        return BenefitPage(
            items=items, total=sum(counts.values()), page=page, page_size=page_size,
            sources=[_source_result(snapshot, counts.get(src, 0)) for src, snapshot in snapshots.items()],
            latest_source_runs={src: snapshot["latest_run_id"] for src, snapshot in snapshots.items() if snapshot["latest_run_id"]},
        )

    def get(self, benefit_id: str, conditions: ConfirmedConditions | None = None) -> BenefitItem | None:
        parsed = parse_benefit_id(benefit_id)
        if parsed is None:
            return None
        source, external_id = parsed
        with self._database.connection() as connection:
            connection.execute(READ_ONLY)
            snapshot = connection.execute(SOURCE_SNAPSHOTS, ([source],)).fetchone()
            version_id = snapshot["dataset_version_id"]
            if version_id is not None:
                row = connection.execute(PUBLISHED_DETAILS, (version_id, source, external_id)).fetchone()
                if row is not None:
                    return _benefit(row, snapshot, conditions)
            if _has_imported_notices(connection):
                row = connection.execute(
                    f"select * from ({IMPORTED_NOTICES}) as selected where selected.external_id = %s",
                    ([source], external_id),
                ).fetchone()
                if row is not None:
                    row["archived"] = version_id is not None
                    snapshot["published_at"] = row["published_at"]
                    return _benefit(row, snapshot, conditions)
        return None
