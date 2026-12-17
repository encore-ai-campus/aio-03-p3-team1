"""Explicit PostgreSQL integration check; rolls back fixtures and never calls OpenAI."""

from uuid import uuid4

from app.core.config import Settings
from app.core.database import Database
from app.features.benefits.embeddings import DIMENSIONS, DOCUMENT_HASH, vector_literal
from app.features.benefits.hybrid import HybridSearch


class FixedEmbedder:
    model = "integration-fixture"

    def query(self, text):
        return [1.0] + [0.0] * (DIMENSIONS - 1)


def main():
    settings = Settings()
    prefix = "test-" + uuid4().hex
    vector = vector_literal(FixedEmbedder().query(""))
    with Database(settings).connection() as connection:
        try:
            connection.execute("""
                create temporary table hybrid_fixture (
                    source text, external_id text, title text, summary text, target text, category text, region text
                ) on commit drop
            """)
            for suffix, source, region in (
                ("good", "gov24", "서울"), ("region", "gov24", "부산"),
                ("source", "bizinfo", "서울"), ("stale", "gov24", "서울"),
            ):
                connection.execute(
                    "insert into hybrid_fixture values (%s,%s,'면접 이동 실비','교통비 보조','개인','고용',%s)",
                    (source, prefix + suffix, region),
                )
            connection.execute(f"""
                insert into public.notice_embeddings (source, source_id, model, content_hash, embedding)
                select source, external_id, 'integration-fixture', {DOCUMENT_HASH}, %s::extensions.vector
                  from hybrid_fixture
            """, (vector,))
            connection.execute("update hybrid_fixture set summary = '변경된 원문' where external_id = %s", (prefix + "stale",))
            hybrid = HybridSearch(settings, FixedEmbedder())
            result = hybrid.lookup(connection, "이동 비용", "select * from hybrid_fixture where source=%s and region=%s", ["gov24", "서울"])
            assert result is not None, "Vector lookup unexpectedly fell back"
            assert result.semantic == {"gov24:" + prefix + "good": 1}, result.semantic
            # A failed optional lookup must not poison the surrounding SQL transaction.
            assert hybrid.lookup(connection, "이동 비용", "select * from nonexistent_hybrid_fixture", []) is None
            assert connection.execute("select 1 as healthy").fetchone()["healthy"] == 1
            print("PASS: semantic retrieval, source/region isolation, stale-content exclusion, savepoint recovery")
        finally:
            connection.rollback()


if __name__ == "__main__":
    main()
