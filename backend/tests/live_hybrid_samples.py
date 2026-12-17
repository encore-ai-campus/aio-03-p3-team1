"""Compare real public-notice retrieval with fixed example queries; uses embedding API."""

import json

from app.core.config import Settings
from app.core.database import Database
from app.core.model_usage import usage_scope
from app.features.benefits.embeddings import Embedder
from app.features.benefits.hybrid import HybridSearch
from app.features.benefits.repository import PostgresBenefitCatalog
from app.features.consultations.schemas import ConfirmedConditions


def main():
    settings = Settings()
    database = Database(settings)
    catalog = PostgresBenefitCatalog(database, HybridSearch(settings, Embedder(settings)))
    keyword = PostgresBenefitCatalog(database)
    # Fixed test conditions stay in SQL; only the search phrase is sent for embedding.
    conditions = ConfirmedConditions(personal={"residence": "서울특별시 관악구"})
    with usage_scope() as usage:
        for query in ("구직", "대학교 등록금", "월세 부담"):
            options = dict(source="gov24", query=query, conditions=conditions, restrict_region=True, sort="match", page_size=6)
            lexical = keyword.search(**options)
            result = catalog.search(**options)
            assert result.retrieval_mode == "hybrid", "Search unexpectedly fell back"
            assert all(item.verdict != "not_match" for item in result.items)
            print(json.dumps({"query": query, "keyword_total": lexical.total, "hybrid_total": result.total,
                              "titles": [item.title for item in result.items]}, ensure_ascii=False), flush=True)
            # The exploration page uses the same query vector without another API call.
            catalog.search(**{**options, "page": 2})
        print(json.dumps({"model_usage": usage.snapshot()}))


if __name__ == "__main__":
    main()
