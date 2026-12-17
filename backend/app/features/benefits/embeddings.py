import math

from openai import OpenAI

from app.core.config import Settings
from app.core.model_usage import cache_hit, model_call
from app.core.ttl_cache import TTLCache


DIMENSIONS = 512
DOCUMENT_HASH = """md5(concat_ws(E'\n', coalesce(title, ''), coalesce(summary, ''),
                                  coalesce(target, ''), coalesce(category, '')))"""


def document_text(row: dict) -> str:
    text = "\n".join(str(row.get(field) or "") for field in ("title", "summary", "target", "category"))
    # Each token needs at least one byte. This upper bound also protects multilingual inputs.
    return text.encode("utf-8")[:6000].decode("utf-8", errors="ignore").strip() or "공공 지원 공고"


def vector_literal(vector: list[float]) -> str:
    if len(vector) != DIMENSIONS or not all(math.isfinite(value) for value in vector) or not any(vector):
        raise ValueError("Invalid embedding vector")
    return "[" + ",".join(str(value) for value in vector) + "]"


class Embedder:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.model = settings.embedding_model
        self.cache = TTLCache()

    def batch(self, texts: list[str]) -> list[list[float]]:
        with model_call("embedding", self.model) as responses:
            with OpenAI(
                api_key=self.settings.openai_api_key.get_secret_value(), timeout=15, max_retries=0,
            ) as client:
                response = client.embeddings.create(
                    model=self.model, input=texts, dimensions=DIMENSIONS, encoding_format="float",
                )
                responses.append(response)
        ordered = sorted(response.data, key=lambda item: item.index)
        if [item.index for item in ordered] != list(range(len(texts))):
            raise ValueError("Embedding response is incomplete")
        vectors = [item.embedding for item in ordered]
        for vector in vectors:
            vector_literal(vector)
        return vectors

    def query(self, text: str) -> list[float]:
        value, hit = self.cache.get_or_create(
            (self.model, text), lambda: self.batch([text.encode("utf-8")[:6000].decode("utf-8", errors="ignore")])[0],
        )
        if hit:
            cache_hit("embedding", self.model)
        return value
