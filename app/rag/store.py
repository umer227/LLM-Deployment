"""Sentence-Transformer embeddings + ChromaDB vector store."""
from __future__ import annotations

import os
from functools import lru_cache

COLLECTION = os.getenv("CHROMA_COLLECTION", "p5_realestate")
_LOCAL_EMBED = os.path.join(os.path.dirname(__file__), "..", "..", ".cache", "models", "all-MiniLM-L6-v2")
EMBED_MODEL = os.getenv("EMBED_MODEL") or (
    _LOCAL_EMBED if os.path.isdir(_LOCAL_EMBED) else "sentence-transformers/all-MiniLM-L6-v2")


@lru_cache(maxsize=1)
def embedder():
    from sentence_transformers import SentenceTransformer
    return SentenceTransformer(EMBED_MODEL, device="cpu")


def embed(texts: list[str]) -> list[list[float]]:
    vecs = embedder().encode(texts, normalize_embeddings=True, batch_size=16, show_progress_bar=False)
    return [v.tolist() for v in vecs]


def client():
    """HTTP client for the ChromaDB server (Docker / K8s); local folder when CHROMA_HOST is unset."""
    import chromadb
    from chromadb.config import Settings
    host = os.getenv("CHROMA_HOST")
    settings = Settings(anonymized_telemetry=False)
    if host:
        return chromadb.HttpClient(host=host, port=int(os.getenv("CHROMA_PORT", "8000")), settings=settings)
    path = os.getenv("CHROMA_PATH", os.path.join(os.path.dirname(__file__), "..", "..", ".chroma"))
    return chromadb.PersistentClient(path=path, settings=settings)


def collection(cl=None):
    cl = cl or client()
    return cl.get_or_create_collection(COLLECTION, metadata={"hnsw:space": "cosine"})


def build_index(chunks: list[dict], reset: bool = True, cl=None) -> int:
    cl = cl or client()
    if reset:
        try:
            cl.delete_collection(COLLECTION)
        except Exception:  # noqa: BLE001 - collection did not exist yet
            pass
    col = collection(cl)
    col.add(ids=[c["id"] for c in chunks],
            documents=[c["text"] for c in chunks],
            embeddings=embed([f"{c['heading']}. {c['text']}" for c in chunks]),
            metadatas=[{"section": c["section"], "heading": c["heading"], "page": c["page"]} for c in chunks])
    return col.count()


def search(question: str, k: int = 4, col=None) -> list[dict]:
    """Top-k chunks with cosine similarity (1 - distance)."""
    col = col or collection()
    res = col.query(query_embeddings=embed([question]), n_results=k,
                    include=["documents", "metadatas", "distances"])
    hits = []
    for doc, meta, dist in zip(res["documents"][0], res["metadatas"][0], res["distances"][0]):
        hits.append({"text": doc, "section": str(meta["section"]), "heading": meta["heading"],
                     "page": int(meta["page"]), "score": round(1.0 - float(dist), 4)})
    return hits
