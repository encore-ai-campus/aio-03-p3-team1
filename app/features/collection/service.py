import logging
from collections.abc import Callable

import httpx

from app.core.config import Settings
from app.core.database import DatabaseUnavailable
from app.core.errors import ApiError
from app.features.collection.mapping import NoticeRecord, to_notice
from app.features.collection.public_api import FetchError, Source, fetch_page
from app.features.collection.repository import CollectionRepository, DuplicateRun
from app.features.collection.schemas import CollectionRequest, CollectionResult, SourceCollectionResult


logger = logging.getLogger(__name__)


class CollectionService:
    """Fetch a few pages per source and upsert them into public.notice.

    A source that fails keeps its existing rows, so search still works.
    """

    def __init__(
        self,
        settings: Settings,
        repository: CollectionRepository,
        client_factory: Callable[[], httpx.Client] | None = None,
    ):
        self._settings = settings
        self._repository = repository
        self._client_factory = client_factory or (
            lambda: httpx.Client(
                timeout=settings.public_api_timeout_seconds,
                headers={"Accept": "application/json"},
                follow_redirects=False,
            )
        )

    def _key(self, source: Source) -> str | None:
        setting = self._settings.gov24_service_key if source == "gov24" else self._settings.bizinfo_service_key
        value = setting.get_secret_value().strip() if setting else ""
        return value or None

    def collect(self, request: CollectionRequest, *, full_scan_pages: int | None = None) -> CollectionResult:
        # HTTP requests keep their small page limit. Only the scheduled CLI opts into a full scan.
        if full_scan_pages is not None and not 1 <= full_scan_pages <= 500:
            raise ValueError("full_scan_pages must be between 1 and 500")
        try:
            run_id = self._repository.start_run(request.github_run_id, request.github_run_attempt)
        except DuplicateRun:
            raise ApiError(409, "COLLECTION_RUN_EXISTS", "이미 기록된 GitHub Actions 실행입니다.") from None
        except DatabaseUnavailable:
            raise ApiError(503, "COLLECTION_UNAVAILABLE", "지금은 수집 기록을 저장할 수 없습니다.") from None

        results = []
        try:
            with self._client_factory() as client:
                for source in dict.fromkeys(request.sources):
                    results.append(self._collect_source(client, run_id, source, request, full_scan_pages))
        except Exception:
            self._finish(run_id, "failed")
            raise

        succeeded = sum(result.status == "succeeded" for result in results)
        status = "succeeded" if succeeded == len(results) else "partial" if succeeded else "failed"
        self._finish(run_id, status)
        return CollectionResult(run_id=run_id, status=status, sources=results)

    def _finish(self, run_id, status: str) -> None:
        try:
            self._repository.finish_run(run_id, status)
        except Exception as exc:
            logger.error("Could not finish collection run %s (%s)", run_id, type(exc).__name__)

    def _collect_source(
        self, client: httpx.Client, run_id, source: Source, request: CollectionRequest,
        full_scan_pages: int | None = None,
    ) -> SourceCollectionResult:
        try:
            source_run_id = self._repository.start_source(run_id, source)
        except DatabaseUnavailable:
            raise ApiError(503, "COLLECTION_UNAVAILABLE", "지금은 수집 기록을 저장할 수 없습니다.") from None

        fetched: list[dict] = []
        notices: dict[str, NoticeRecord] = {}
        error_code, was_fetched = None, False
        key = self._key(source)
        if key is None:
            error_code = "SOURCE_KEY_MISSING"
        else:
            try:
                for page_no in range(1, (full_scan_pages or request.pages) + 1):
                    page = fetch_page(client, source, page_no, request.per_page, key)
                    fetched.extend(page.items)
                    if len(page.items) < request.per_page or (
                        page.total_count is not None and page_no * request.per_page >= page.total_count
                    ):
                        break
                else:
                    if full_scan_pages is not None:
                        # Do not publish a truncated snapshot as a successful daily refresh.
                        raise FetchError("PAGE_LIMIT_REACHED")
                was_fetched = True
            except FetchError as error:
                error_code = error.code

        if error_code is None:
            for item in fetched:
                notice = to_notice(source, item)
                if notice is not None:
                    notices[notice.external_id] = notice  # the last copy of a duplicated ID wins
            if not notices:
                error_code = "NO_VALID_NOTICES"

        if error_code is None:
            try:
                self._repository.publish_source(source_run_id, list(notices.values()))
            except Exception as exc:
                logger.error("Could not upsert %s notices (%s)", source, type(exc).__name__)
                error_code = "NOTICE_WRITE_FAILED"

        if error_code is not None:
            try:
                self._repository.fail_source(source_run_id, error_code, fetched=was_fetched)
            except Exception as exc:
                logger.error("Could not record %s failure (%s)", source, type(exc).__name__)

        return SourceCollectionResult(
            source=source,
            source_run_id=source_run_id,
            status="failed" if error_code else "succeeded",
            fetched_count=len(fetched),
            notice_count=0 if error_code else len(notices),
            skipped_count=len(fetched) - len(notices) if was_fetched else 0,
            error_code=error_code,
        )
