import logging
from dataclasses import dataclass

import psycopg

from app.core.config import Settings
from app.features.benefits.embeddings import DOCUMENT_HASH, Embedder, vector_literal
from app.features.benefits.queries import consultation_search_terms


logger = logging.getLogger(__name__)


def row_key(row: dict) -> str:
    return row["source"] + ":" + row["external_id"]


def keyword_match(row: dict, query: str) -> bool:
    text = " ".join(str(row.get(field) or "") for field in ("title", "summary", "target", "category", "region", "agency")).casefold()
    return any(term.casefold() in text for term in consultation_search_terms(query))


@dataclass
class HybridMatches:
    semantic: dict[str, int]

    def scores(self, rows: list[dict], query: str) -> dict[str, float]:
        keyword = [row_key(row) for row in rows if keyword_match(row, query)]
        scores = {key: 1 / (60 + rank) for rank, key in enumerate(keyword, 1)}
        for key, rank in self.semantic.items():
            scores[key] = scores.get(key, 0) + 1 / (60 + rank)
        return scores


class HybridSearch:
    def __init__(self, settings: Settings, embedder: Embedder):
        self.settings = settings
        self.embedder = embedder

    def lookup(self, connection, query: str, eligible_sql: str, params: list) -> HybridMatches | None:
        try:
            # A savepoint keeps an optional vector-table error from aborting the normal SQL search.
            with connection.transaction():
                exists = connection.execute(
                    "select to_regclass('public.notice_embeddings') is not null as present",
                ).fetchone()["present"]
                if not exists:
                    return None
                available = connection.execute(
                    "select exists(select 1 from public.notice_embeddings where model = %s) as present",
                    (self.embedder.model,),
                ).fetchone()["present"]
                if not available:
                    return None
                vector = vector_literal(self.embedder.query(query))
                rows = connection.execute(
                    f"""
                    with eligible as ({eligible_sql})
                    select eligible.source, eligible.external_id,
                           1 - (vectors.embedding <=> %s::extensions.vector) as similarity
                      from eligible
                      join public.notice_embeddings as vectors
                        on vectors.source = eligible.source and vectors.source_id = eligible.external_id
                       and vectors.model = %s and vectors.content_hash = {DOCUMENT_HASH}
                     where 1 - (vectors.embedding <=> %s::extensions.vector) >= %s
                     order by vectors.embedding <=> %s::extensions.vector, eligible.source, eligible.external_id
                     limit %s
                    """,
                    (*params, vector, self.embedder.model, vector, self.settings.hybrid_min_similarity,
                     vector, self.settings.hybrid_candidate_limit),
                ).fetchall()
            return HybridMatches({row_key(row): rank for rank, row in enumerate(rows, 1)})
        except (psycopg.Error, ValueError, RuntimeError) as error:
            logger.warning("Hybrid search fell back to keyword search (%s)", type(error).__name__)
            return None
        except Exception as error:
            # Includes a transient embedding-provider error. Normal SQL results remain usable.
            logger.warning("Embedding lookup unavailable (%s)", type(error).__name__)
            return None
