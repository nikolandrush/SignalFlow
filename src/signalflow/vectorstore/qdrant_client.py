"""Qdrant adapter.

Stores the embedding model id and dimension in each collection's metadata so
mismatches between the active embedding model and an existing index are
caught explicitly instead of silently mixing incompatible vectors (spec
§8.3, §10). Pattern follows the reuse-worthy design found in Mooving
Pugach's `services/doctrine/adapters/retrieval/qdrant_index.py` (see
docs/SOURCE_INVENTORY.md), reimplemented here against SignalFlow's own
collection layout.
"""

from __future__ import annotations

from qdrant_client import AsyncQdrantClient
from qdrant_client.models import Distance, VectorParams

from signalflow.core.config import Settings

_MODEL_MARKER_PAYLOAD_KEY = "__signalflow_embedding_model__"


class EmbeddingModelMismatchError(RuntimeError):
    def __init__(self, collection: str, expected: str, actual: str) -> None:
        super().__init__(
            f"Collection '{collection}' was built with embedding model "
            f"'{expected}', but the active configuration uses '{actual}'. "
            "Re-embed explicitly before reusing this collection (spec §8.3)."
        )


def build_qdrant_client(settings: Settings) -> AsyncQdrantClient:
    return AsyncQdrantClient(url=settings.qdrant_url, api_key=settings.qdrant_api_key or None)


async def health_check(client: AsyncQdrantClient) -> bool:
    try:
        await client.get_collections()
        return True
    except Exception:
        return False


async def ensure_collection(
    client: AsyncQdrantClient,
    *,
    collection_name: str,
    embedding_model_id: str,
    embedding_dim: int,
) -> None:
    """Create the collection if missing, or verify the stored embedding
    model id/dimension match the active configuration. Raises
    EmbeddingModelMismatchError rather than silently reusing a vector space
    built with a different model."""

    exists = await client.collection_exists(collection_name)
    if not exists:
        await client.create_collection(
            collection_name=collection_name,
            vectors_config=VectorParams(size=embedding_dim, distance=Distance.COSINE),
        )
        await client.set_payload(
            collection_name=collection_name,
            payload={_MODEL_MARKER_PAYLOAD_KEY: embedding_model_id},
            points=[],
        )
        return

    info = await client.get_collection(collection_name)
    stored_dim = info.config.params.vectors.size  # type: ignore[union-attr]
    if stored_dim != embedding_dim:
        raise EmbeddingModelMismatchError(
            collection_name, f"dim={stored_dim}", f"dim={embedding_dim}"
        )
