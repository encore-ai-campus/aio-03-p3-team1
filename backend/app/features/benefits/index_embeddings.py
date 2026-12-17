"""Create/update vectors for changed public notices. Re-running skips unchanged documents."""

import argparse
import json

from app.core.config import Settings
from app.core.database import Database
from app.core.model_usage import usage_scope
from app.features.benefits.embeddings import DOCUMENT_HASH, Embedder, document_text, vector_literal


def index_notices(database: Database, embedder: Embedder, limit: int, batch_size: int) -> dict:
    indexed, skipped = 0, 0
    with database.connection() as connection:
        locked = connection.execute("select pg_try_advisory_lock(72831042) as locked").fetchone()["locked"]
        connection.commit()
        if not locked:
            raise RuntimeError("Another embedding indexer is running")
        try:
            rows = connection.execute(
                f"""
                select source, source_id::text, title, summary, target, category, {DOCUMENT_HASH} as content_hash
                  from public.notice
                 where source in ('gov24', 'bizinfo') and nullif(trim(title), '') is not null
                   and not exists (
                     select 1 from public.notice_embeddings as indexed
                      where indexed.source = notice.source and indexed.source_id = notice.source_id::text
                        and indexed.model = %s and indexed.content_hash = {DOCUMENT_HASH}
                   )
                 order by source, source_id
                 limit %s
                """, (embedder.model, limit),
            ).fetchall()
            connection.commit()
            for start in range(0, len(rows), batch_size):
                batch = rows[start:start + batch_size]
                vectors = embedder.batch([document_text(row) for row in batch])
                with connection.cursor() as cursor:
                    cursor.executemany(
                        f"""
                        insert into public.notice_embeddings (source, source_id, model, content_hash, embedding)
                        select source, source_id::text, %s, %s, %s::extensions.vector
                          from public.notice
                         where source = %s and source_id::text = %s and {DOCUMENT_HASH} = %s
                        on conflict (source, source_id, model) do update
                           set content_hash = excluded.content_hash, embedding = excluded.embedding, indexed_at = now()
                        """, [(embedder.model, row["content_hash"], vector_literal(vector),
                               row["source"], row["source_id"], row["content_hash"])
                              for row, vector in zip(batch, vectors, strict=True)],
                    )
                    indexed += cursor.rowcount
                    skipped += len(batch) - cursor.rowcount
                connection.commit()
                print(json.dumps({"indexed": indexed, "changed_during_indexing": skipped}), flush=True)
        finally:
            connection.rollback()
            connection.execute("select pg_advisory_unlock(72831042)")
            connection.commit()
    return {"indexed": indexed, "changed_during_indexing": skipped}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit", type=int, default=20000)
    parser.add_argument("--batch-size", type=int, default=16)
    args = parser.parse_args()
    if args.limit < 1 or not 1 <= args.batch_size <= 32:
        parser.error("limit must be positive and batch-size must be between 1 and 32")
    settings = Settings()
    if not settings.openai_api_key:
        parser.error("OPENAI_API_KEY is required")
    with usage_scope() as usage:
        result = index_notices(Database(settings), Embedder(settings), args.limit, args.batch_size)
        print(json.dumps({**result, "model_usage": usage.snapshot()}))


if __name__ == "__main__":
    main()
