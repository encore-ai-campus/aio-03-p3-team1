"""Daily collection followed by incremental embedding indexing (no HTTP admin token needed)."""

import argparse
import json
from contextlib import contextmanager

from app.core.config import Settings
from app.core.database import Database
from app.core.model_usage import usage_scope
from app.features.benefits.embeddings import DOCUMENT_HASH, Embedder
from app.features.benefits.index_embeddings import index_notices
from app.features.collection.repository import PostgresCollectionRepository
from app.features.collection.schemas import CollectionRequest
from app.features.collection.service import CollectionService


LOCK_ID = 72831043


class RefreshBusy(Exception):
    pass


@contextmanager
def refresh_lock(database):
    with database.connection() as connection:
        locked = connection.execute("select pg_try_advisory_lock(%s) as locked", (LOCK_ID,)).fetchone()["locked"]
        connection.commit()
        if not locked:
            raise RefreshBusy
        try:
            yield
        finally:
            connection.rollback()
            connection.execute("select pg_advisory_unlock(%s)", (LOCK_ID,))
            connection.commit()


def pending_embeddings(database, model):
    with database.connection() as connection:
        return connection.execute(f"""
            select count(*) as remaining from public.notice
             where source in ('gov24', 'bizinfo') and nullif(trim(title), '') is not null
               and not exists (
                 select 1 from public.notice_embeddings as indexed
                  where indexed.source = notice.source and indexed.source_id = notice.source_id::text
                    and indexed.model = %s and indexed.content_hash = {DOCUMENT_HASH}
               )
        """, (model,)).fetchone()["remaining"]


def refresh(settings, *, max_pages=500, index_limit=20000, batch_size=16,
            github_run_id=None, github_run_attempt=None):
    required = ("database_url", "gov24_service_key", "bizinfo_service_key", "openai_api_key")
    missing = [name.upper() for name in required
               if not getattr(settings, name) or not getattr(settings, name).get_secret_value().strip()]
    if missing:
        return {"status": "failed", "phase": "configuration", "missing": missing}
    database = Database(settings)
    report = {"status": "failed", "phase": "lock"}
    usage = None
    try:
        with refresh_lock(database), usage_scope() as usage:
            report["phase"] = "preflight"
            pending_embeddings(database, settings.embedding_model)  # Check migration before collecting or spending tokens.
            report["phase"] = "collection"
            result = CollectionService(settings, PostgresCollectionRepository(database)).collect(
                CollectionRequest(per_page=100, github_run_id=github_run_id,
                                  github_run_attempt=github_run_attempt), full_scan_pages=max_pages,
            )
            report["collection"] = result.model_dump(mode="json")
            if result.status == "failed":
                return report
            # A successful source is still indexed when the other source fails.
            report["status"] = "partial"
            report["phase"] = "embedding"
            report["embedding"] = index_notices(database, Embedder(settings), index_limit, batch_size)
            report["embedding"]["remaining"] = pending_embeddings(database, settings.embedding_model)
            report["model_usage"] = usage.snapshot()
            report["status"] = "succeeded" if result.status == "succeeded" and not report["embedding"]["remaining"] else "partial"
            report["phase"] = "finished"
    except RefreshBusy:
        report.update(status="skipped", error_code="REFRESH_ALREADY_RUNNING")
    except Exception as error:
        # Exception messages can contain database URLs or API keys. Report only their type.
        report["error_code"] = type(error).__name__
    if usage is not None:
        report["model_usage"] = usage.snapshot()
    return report


def main(arguments=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--max-pages", type=int, default=500)
    parser.add_argument("--index-limit", type=int, default=20000)
    parser.add_argument("--batch-size", type=int, default=16)
    args = parser.parse_args(arguments)
    if not 1 <= args.max_pages <= 500 or args.index_limit < 1 or not 1 <= args.batch_size <= 32:
        parser.error("max-pages: 1..500, index-limit: positive, batch-size: 1..32")
    report = refresh(Settings(), max_pages=args.max_pages, index_limit=args.index_limit, batch_size=args.batch_size)
    print(json.dumps({"event": "daily_refresh", **report}, ensure_ascii=False), flush=True)
    return 0 if report["status"] == "succeeded" else 3 if report["status"] == "skipped" else 1


if __name__ == "__main__":
    raise SystemExit(main())
