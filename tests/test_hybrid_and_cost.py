from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from threading import Event
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch
from uuid import UUID

from app.core.config import Settings
from app.core.model_usage import usage_scope
from app.core.ttl_cache import TTLCache
from app.features.benefits.embeddings import DIMENSIONS, document_text, vector_literal, Embedder
from app.features.benefits.hybrid import HybridMatches, HybridSearch
from app.features.consultations.decisions import AgentModels, SearchAssignment, SupervisorPlan
from app.features.consultations.schemas import ConsultationRequest
from app.features.consultations.workflow import LangGraphConsultationRunner
from test_consultation_workflow import Catalog
from test_multi_agent_collaboration import supervisor, accept


class EmbeddingTests(TestCase):
    def test_concurrent_identical_cache_requests_share_one_creation(self):
        cache, started, release, calls = TTLCache(), Event(), Event(), []

        def create():
            calls.append(1)
            started.set()
            self.assertTrue(release.wait(2))
            return "vector"

        with ThreadPoolExecutor(max_workers=2) as pool:
            first = pool.submit(cache.get_or_create, "same", create)
            self.assertTrue(started.wait(2))
            second = pool.submit(cache.get_or_create, "same", create)
            # Different keys should not wait for an unrelated network request.
            self.assertEqual(cache.get_or_create("other", lambda: 2), (2, False))
            release.set()
            self.assertEqual(first.result(), ("vector", False))
            self.assertEqual(second.result(), ("vector", True))
        self.assertEqual(calls, [1])

    def test_document_size_and_vector_validation(self):
        self.assertLessEqual(len(document_text({"summary": "가" * 10000}).encode()), 6000)
        for vector in ([1], [0.0] * DIMENSIONS, [float("nan")] * DIMENSIONS):
            with self.assertRaises(ValueError):
                vector_literal(vector)

    def test_identical_query_is_embedded_once_with_usage_reported(self):
        embedder = Embedder(Settings(_env_file=None, openai_api_key="test"))
        with patch("app.features.benefits.embeddings.OpenAI") as client, usage_scope() as usage:
            create = client.return_value.__enter__.return_value.embeddings.create
            create.return_value = SimpleNamespace(
                data=[SimpleNamespace(index=0, embedding=[1.0] + [0.0] * (DIMENSIONS - 1))],
                usage=SimpleNamespace(prompt_tokens=12),
            )
            self.assertEqual(embedder.query("생활비"), embedder.query("생활비"))
            self.assertEqual(create.call_count, 1)
            stats = usage.snapshot()[0]
            self.assertEqual((stats["calls"], stats["cache_hits"], stats["input_tokens"]), (1, 1, 12))

    def test_cache_never_keeps_failed_requests(self):
        cache, calls = TTLCache(), []

        def fail():
            calls.append(1)
            raise RuntimeError()

        for _ in range(2):
            with self.assertRaises(RuntimeError):
                cache.get_or_create("key", fail)
        self.assertEqual(len(calls), 2)

    def test_rrf_prefers_agreement_between_keyword_and_vector(self):
        rows = [{"source": "gov24", "external_id": str(i), "title": title} for i, title in enumerate(
            ("면접 준비 지원", "교통 실비 보조", "면접 교육"), 1
        )]
        scores = HybridMatches({"gov24:2": 1, "gov24:1": 2}).scores(rows, "면접")
        self.assertGreater(scores["gov24:1"], scores["gov24:2"])
        self.assertGreater(scores["gov24:1"], scores["gov24:3"])

    def test_general_request_words_do_not_promote_an_unrelated_subject(self):
        from app.features.benefits.hybrid import keyword_match

        self.assertTrue(keyword_match({"title": "청년월세 지원"}, "월세 부담"))
        self.assertFalse(keyword_match({"title": "의료비 본인부담 면제"}, "월세 부담"))

    def test_missing_index_does_not_spend_tokens_and_provider_failure_falls_back(self):
        from unittest.mock import MagicMock

        connection, embedder = MagicMock(), MagicMock()
        connection.transaction.side_effect = lambda: nullcontext()
        settings = Settings(_env_file=None)
        hybrid = HybridSearch(settings, embedder)
        connection.execute.return_value.fetchone.return_value = {"present": False}
        self.assertIsNone(hybrid.lookup(connection, "구직", "select 1", []))
        embedder.query.assert_not_called()
        connection.execute.return_value.fetchone.return_value = {"present": True}
        embedder.query.side_effect = RuntimeError("unavailable")
        self.assertIsNone(hybrid.lookup(connection, "구직", "select 1", []))

    def test_hybrid_extends_keyword_candidates_without_dropping_region_filter(self):
        from test_benefits import StubDatabase, NOTICE, snapshot, PUBLISHED_AT
        from app.features.benefits.repository import PostgresBenefitCatalog
        from app.features.consultations.schemas import ConfirmedConditions

        class Database(StubDatabase):
            def execute(self, sql, params=None):
                if "count(*)" in sql or sql.startswith("select selected.*"):
                    self.last_sql, self.last_params = sql, params
                    # The semantic ID is inserted before the original location parameter.
                    self_test.assertEqual(params[5], ["gov24:semantic"])
                    self_test.assertEqual(params[6], ["서울"])
                    self_test.assertIn("and selected.region = any", sql)
                    if "count(*)" in sql:
                        from test_benefits import Rows
                        return Rows([{"source": "gov24", "count": 1}])
                    from test_benefits import Rows
                    return Rows(self.imported)
                return super().execute(sql, params)

        class Hybrid:
            def lookup(self, connection, query, sql, params):
                self_test.assertEqual(params[3:5], [None, None])
                self_test.assertIn("selected.region = any", sql)
                return HybridMatches({"gov24:semantic": 1})

        self_test = self
        row = {**NOTICE, "external_id": "semantic", "title": "통행 비용 보조", "summary": "대중교통 실비 제공",
               "target": "개인", "criteria": {}, "published_at": PUBLISHED_AT}
        database = Database([snapshot("gov24", published=True)], [], imported=[row])
        page = PostgresBenefitCatalog(database, Hybrid()).search(
            source="gov24", query="면접", sort="match", restrict_region=True,
            conditions=ConfirmedConditions(personal={"residence": "서울", "age_years": 29}),
        )
        self.assertEqual(page.retrieval_mode, "hybrid")
        self.assertEqual((page.total, len(page.items)), (1, 1))
        self.assertIn("의미", page.items[0].recommendation_reasons[0])


class CostTests(TestCase):
    def test_indexer_skips_unchanged_rows_and_releases_lock(self):
        from unittest.mock import MagicMock
        from app.features.benefits.index_embeddings import index_notices

        database, connection, embedder = MagicMock(), MagicMock(), MagicMock()
        database.connection.side_effect = lambda: nullcontext(connection)
        connection.execute.return_value.fetchone.return_value = {"locked": True}
        connection.execute.return_value.fetchall.return_value = []
        result = index_notices(database, embedder, limit=100, batch_size=32)
        self.assertEqual(result, {"indexed": 0, "changed_during_indexing": 0})
        embedder.batch.assert_not_called()
        statements = [call.args[0] for call in connection.execute.call_args_list]
        self.assertTrue(any("indexed.content_hash" in sql for sql in statements))
        self.assertTrue(any("pg_advisory_unlock" in sql for sql in statements))

    def test_role_decision_cache_reports_hit_and_does_not_call_api_again(self):
        models = AgentModels(Settings(_env_file=None, openai_api_key="test", openai_model="test-model"))
        request = ConsultationRequest(question="구직 지원", scope="personal", search_topic="구직")
        with patch("app.features.consultations.decisions.OpenAI") as client, usage_scope() as usage:
            parse = client.return_value.__enter__.return_value.responses.parse
            parse.return_value = SimpleNamespace(
                status="completed", output_parsed=SupervisorPlan(assignments=[
                    SearchAssignment(source="gov24", query="구직", purpose="구직 지원 탐색"),
                ]), usage=SimpleNamespace(input_tokens=100, output_tokens=20, input_tokens_details=SimpleNamespace(cached_tokens=30)),
            )
            first = models.supervise(request, ["gov24"])
            second = models.supervise(request, ["gov24"])
            self.assertEqual(first, second)
            self.assertIsNot(first, second)
            self.assertEqual(parse.call_count, 1)
            stats = usage.snapshot()[0]
            self.assertEqual((stats["input_tokens"], stats["output_tokens"], stats["cache_hits"]), (100, 20, 1))

    def test_condition_only_recheck_reuses_planning_but_still_queries_and_verifies(self):
        catalog, plan_calls, search_calls, reviews = Catalog(), [], [], []

        def plan(request, sources):
            plan_calls.append(1)
            return supervisor(request, sources)

        from app.features.consultations.decisions import SearchDecision

        def search(*args):
            search_calls.append(1)
            return SearchDecision(query="구직", reasoning="구직 지원 검색")

        def verify(*args):
            reviews.append(1)
            return accept()

        runner = LangGraphConsultationRunner(catalog, supervisor=plan, specialist_planner=search, verifier=verify)
        first = runner(UUID(int=1), ConsultationRequest(
            question="구직 지원", scope="personal", search_topic="구직",
            confirmed_conditions={"personal": {"age_years": 29}},
        ))
        second = runner(UUID(int=2), ConsultationRequest(
            question="1인 가구예요", scope="personal", search_topic="구직",
            confirmed_conditions={"personal": {"age_years": 29, "household_type": "one"}},
        ), reuse_queries=first.response.search_queries)
        self.assertEqual((len(plan_calls), len(search_calls), len(reviews), len(catalog.calls)), (1, 1, 2, 2))
        self.assertEqual(catalog.calls[-1][2].personal.household_type, "one")
        self.assertEqual(next(step for step in second.steps if step.node == "PLAN").summary["planning_mode"], "cache")
