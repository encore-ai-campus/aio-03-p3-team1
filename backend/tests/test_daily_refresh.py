from contextlib import nullcontext
from unittest import TestCase
from unittest.mock import MagicMock, patch
from uuid import uuid4

import httpx

from app.core.config import Settings
from app.features.collection.refresh import RefreshBusy, refresh, refresh_lock
from app.features.collection.schemas import CollectionRequest, CollectionResult, SourceCollectionResult
from app.features.collection.service import CollectionService
from tests.test_collection import GOV24_ITEMS, MemoryCollectionStore, provider


SETTINGS = Settings(_env_file=None, database_url="postgresql://test", gov24_service_key="test",
                    bizinfo_service_key="test", openai_api_key="test")


def collected(status):
    return CollectionResult(run_id=uuid4(), status=status, sources=[SourceCollectionResult(
        source=source, source_run_id=uuid4(), status="failed" if failed else "succeeded",
        fetched_count=0 if failed else 1, notice_count=0 if failed else 1, skipped_count=0,
        error_code="SOURCE_TIMEOUT" if failed else None,
    ) for source, failed in (("gov24", status == "failed"), ("bizinfo", status != "succeeded"))])


class RefreshTests(TestCase):
    def execute(self, collection_status="succeeded", remaining=0, index_error=None):
        with patch("app.features.collection.refresh.refresh_lock", return_value=nullcontext()), \
                patch("app.features.collection.refresh.Database"), \
                patch("app.features.collection.refresh.CollectionService") as service, \
                patch("app.features.collection.refresh.pending_embeddings", side_effect=[3, remaining]), \
                patch("app.features.collection.refresh.index_notices") as index:
            service.return_value.collect.return_value = collected(collection_status)
            index.return_value = {"indexed": 3, "changed_during_indexing": 0}
            index.side_effect = index_error
            report = refresh(SETTINGS)
            return report, service.return_value.collect, index

    def test_success_collects_full_catalog_before_indexing(self):
        report, collect, index = self.execute()
        self.assertEqual(report["status"], "succeeded")
        self.assertEqual(collect.call_args.kwargs["full_scan_pages"], 500)
        self.assertEqual(collect.call_args.args[0].per_page, 100)
        index.assert_called_once()
        self.assertEqual(report["embedding"]["remaining"], 0)

    def test_github_execution_is_saved_with_the_collection_run(self):
        with patch("app.features.collection.refresh.refresh_lock", return_value=nullcontext()), \
                patch("app.features.collection.refresh.pending_embeddings", return_value=0), \
                patch("app.features.collection.refresh.index_notices", return_value={"indexed": 0}), \
                patch("app.features.collection.refresh.CollectionService") as service:
            service.return_value.collect.return_value = collected("succeeded")
            refresh(SETTINGS, github_run_id=123, github_run_attempt=2)
        request = service.return_value.collect.call_args.args[0]
        self.assertEqual((request.github_run_id, request.github_run_attempt), (123, 2))

    def test_partial_collection_still_indexes_successful_source_and_reports_failure(self):
        report, _, index = self.execute("partial")
        self.assertEqual(report["status"], "partial")
        index.assert_called_once()
        self.assertEqual(report["collection"]["sources"][1]["error_code"], "SOURCE_TIMEOUT")

    def test_total_collection_failure_does_not_spend_embedding_tokens(self):
        report, _, index = self.execute("failed")
        self.assertEqual(report["status"], "failed")
        index.assert_not_called()

    def test_embedding_failure_preserves_successful_collection_and_redacts_exception(self):
        report, _, _ = self.execute(index_error=RuntimeError("secret-key-must-not-appear"))
        self.assertEqual(report["status"], "partial")
        self.assertEqual(report["collection"]["status"], "succeeded")
        self.assertEqual(report["phase"], "embedding")
        self.assertNotIn("secret-key", str(report))

    def test_unindexed_backlog_is_not_reported_as_success(self):
        report, _, _ = self.execute(remaining=2)
        self.assertEqual(report["status"], "partial")
        self.assertEqual(report["embedding"]["remaining"], 2)

    def test_missing_configuration_fails_before_any_external_call(self):
        with patch("app.features.collection.refresh.Database") as database:
            report = refresh(Settings(_env_file=None))
        self.assertEqual(report["phase"], "configuration")
        self.assertIn("OPENAI_API_KEY", report["missing"])
        database.assert_not_called()

    def test_schema_preflight_prevents_collection_when_embedding_table_is_missing(self):
        with patch("app.features.collection.refresh.refresh_lock", return_value=nullcontext()), \
                patch("app.features.collection.refresh.pending_embeddings", side_effect=RuntimeError), \
                patch("app.features.collection.refresh.CollectionService") as service:
            report = refresh(SETTINGS)
        self.assertEqual(report["phase"], "preflight")
        service.assert_not_called()

    def test_concurrent_refresh_does_not_collect(self):
        with patch("app.features.collection.refresh.refresh_lock", side_effect=RefreshBusy), \
                patch("app.features.collection.refresh.CollectionService") as service:
            report = refresh(SETTINGS)
        self.assertEqual(report["error_code"], "REFRESH_ALREADY_RUNNING")
        service.assert_not_called()

    def test_lock_is_released_even_when_job_fails(self):
        connection = MagicMock()
        connection.execute.return_value.fetchone.return_value = {"locked": True}
        database = MagicMock()
        database.connection.side_effect = lambda: nullcontext(connection)
        with self.assertRaises(RuntimeError), refresh_lock(database):
            raise RuntimeError("failed")
        self.assertIn("pg_advisory_unlock", connection.execute.call_args.args[0])


class FullScanTests(TestCase):
    def collect(self, items, max_pages):
        store = MemoryCollectionStore()
        service = CollectionService(SETTINGS, store, lambda: httpx.Client(
            transport=httpx.MockTransport(provider(gov24=items))))
        result = service.collect(CollectionRequest(sources=["gov24"], pages=1, per_page=1),
                                 full_scan_pages=max_pages)
        return result, store

    def test_full_scan_reads_past_public_request_page_limit(self):
        items = [{**GOV24_ITEMS[0], "서비스ID": f"G{i}"} for i in range(7)]
        result, store = self.collect(items, 10)
        self.assertEqual(result.status, "succeeded")
        self.assertEqual(len(store.notice), 7)

    def test_limit_exhaustion_does_not_publish_truncated_source(self):
        result, store = self.collect(GOV24_ITEMS, 2)
        self.assertEqual(result.status, "failed")
        self.assertEqual(result.sources[0].error_code, "PAGE_LIMIT_REACHED")
        self.assertEqual(store.notice, {})

    def test_exact_last_page_is_success_when_total_is_known(self):
        result, store = self.collect(GOV24_ITEMS[:2], 2)
        self.assertEqual(result.status, "succeeded")
        self.assertEqual(len(store.notice), 2)
