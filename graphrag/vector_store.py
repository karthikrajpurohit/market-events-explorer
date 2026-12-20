"""Vector RAG: embed the chunked corpus into Chroma and retrieve with hybrid dense + BM25 search.

Dense search finds meaning ("crypto sell-off on rate fears"); BM25 catches exact tokens that
embeddings blur (tickers like NVDA, dates like 2024-08-05, "FOMC"). The two ranked lists are merged
with reciprocal rank fusion (RRF), and the top-k chunks go to the answer model.
"""
import re
from functools import lru_cache

from langchain_core.documents import Document

from .config import CHROMA_DIR, COLLECTION, TOP_K
from .corpus import build_documents, chunk_documents

RRF_K = 60
CANDIDATES = 20   # per retriever, before fusion
_DATE = re.compile(r"\b(20\d\d)-(\d\d)-(\d\d)\b")


def _tokens(text: str) -> list[str]:
    # Keep dates and tickers whole (2024-08-05, BRK-B, S&P) so BM25 can match them exactly.
    return re.findall(r"[a-z0-9]+(?:[-&][a-z0-9]+)*", text.lower())


def build_index() -> int:
    """Chunk, embed and store the corpus. Re-run whenever data/market_events.db changes."""
    import shutil
    from langchain_chroma import Chroma
    from .config import get_embeddings

    chunks = chunk_documents(build_documents())
    if CHROMA_DIR.exists():
        shutil.rmtree(CHROMA_DIR)
    store = Chroma(collection_name=COLLECTION, embedding_function=get_embeddings(),
                   persist_directory=str(CHROMA_DIR), collection_metadata={"hnsw:space": "cosine"})
    ids = [c.metadata["chunk_id"] for c in chunks]
    for i in range(0, len(chunks), 128):
        store.add_documents(chunks[i:i + 128], ids=ids[i:i + 128])
    return len(chunks)


@lru_cache(maxsize=1)
def _chroma():
    from langchain_chroma import Chroma
    from .config import get_embeddings
    return Chroma(collection_name=COLLECTION, embedding_function=get_embeddings(), persist_directory=str(CHROMA_DIR))


@lru_cache(maxsize=1)
def _bm25():
    from rank_bm25 import BM25Okapi
    chunks = chunk_documents(build_documents())
    return BM25Okapi([_tokens(c.page_content) for c in chunks]), chunks


def bm25_search(query: str, k: int = CANDIDATES) -> list[Document]:
    bm, chunks = _bm25()
    scores = bm.get_scores(_tokens(query))
    order = sorted(range(len(chunks)), key=lambda i: -scores[i])[:k]
    return [chunks[i] for i in order if scores[i] > 0]


def dense_search(query: str, k: int = CANDIDATES) -> list[tuple[Document, float]]:
    return _chroma().similarity_search_with_relevance_scores(query, k=k)


def hybrid_search(query: str, k: int = TOP_K) -> list[Document]:
    """Reciprocal rank fusion of dense and BM25 results. Each returned chunk carries its fused score."""
    fused: dict[str, float] = {}
    docs: dict[str, Document] = {}
    dense = dense_search(query)
    for rank, (d, sim) in enumerate(dense):
        cid = d.metadata["chunk_id"]
        fused[cid] = fused.get(cid, 0) + 1 / (RRF_K + rank + 1)
        docs[cid] = d
        d.metadata["dense_sim"] = round(float(sim), 3)
    for rank, d in enumerate(bm25_search(query)):
        cid = d.metadata["chunk_id"]
        fused[cid] = fused.get(cid, 0) + 1 / (RRF_K + rank + 1)
        docs.setdefault(cid, d)
    top = sorted(fused, key=lambda c: -fused[c])[:k]
    out = []
    for cid in top:
        d = docs[cid]
        out.append(Document(page_content=d.page_content, metadata={**d.metadata, "rrf": round(fused[cid], 4)}))
    return out


if __name__ == "__main__":
    print("Indexed", build_index(), "chunks into", CHROMA_DIR)
