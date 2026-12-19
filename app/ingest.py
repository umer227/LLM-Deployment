"""Build the ChromaDB collection from data/realestate.pdf (chunks -> MiniLM embeddings -> ChromaDB).

python app/ingest.py            # skip if the collection already has data
python app/ingest.py --reset    # rebuild
"""
import argparse
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rag import pdf_loader, store  # noqa: E402

PDF = os.getenv("PDF_PATH", os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "realestate.pdf"))


def ensure_index(reset: bool = False, retries: int = 30) -> int:
    for i in range(retries):                       # ChromaDB container may still be starting
        try:
            cl = store.client()
            cl.heartbeat()
            break
        except Exception as e:  # noqa: BLE001
            print(f"waiting for ChromaDB ({e.__class__.__name__}) ...", flush=True)
            time.sleep(2)
    col = store.collection(cl)
    if col.count() and not reset:
        print(f"collection '{store.COLLECTION}' already has {col.count()} chunks")
        return col.count()
    chunks = [c.to_dict() for c in pdf_loader.load_chunks(PDF)]
    n = store.build_index(chunks, reset=True, cl=cl)
    print(f"indexed {n} chunks from {os.path.basename(PDF)} into '{store.COLLECTION}' "
          f"(embeddings: {os.path.basename(store.EMBED_MODEL)})")
    return n


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--reset", action="store_true")
    ensure_index(ap.parse_args().reset)
