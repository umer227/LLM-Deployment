"""Streamlit GUI: ask questions about the Punjab Protection of Ownership of Immovable Property Act 2025.

query -> Sentence Transformer -> ChromaDB (top-k chunks) -> MLflow-served Qwen 1.5B (+LoRA)
      -> answer with PDF citations (section + page), or a polite refusal.
"""
import os
import sys
import time

import streamlit as st

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rag import llm_client, metrics, pipeline, prompting, store  # noqa: E402

st.set_page_config(page_title="P5 · Property Act Assistant", page_icon="⚖️", layout="wide")


@st.cache_resource
def _init():
    metrics.start()
    store.embedder()                      # load MiniLM once
    try:
        import ingest
        ingest.ensure_index()             # index the PDF if the collection is empty
    except Exception as e:  # noqa: BLE001 - the sidebar shows ChromaDB status
        print("index check failed:", e)
    return True


_init()

with st.sidebar:
    st.header("Settings")
    top_k = st.slider("Chunks to retrieve (top-k)", 1, 6, int(os.getenv("TOP_K", "3")))
    min_score = st.slider("Refusal threshold (cosine similarity)", 0.0, 0.8,
                          float(os.getenv("MIN_SCORE", prompting.DEFAULT_MIN_SCORE)), 0.05)
    max_tokens = st.slider("Max new tokens", 32, 256, int(os.getenv("MAX_NEW_TOKENS", "96")), 16)
    st.divider()
    st.caption("Services")
    try:
        n = store.collection().count()
        st.success(f"ChromaDB: {n} chunks in '{store.COLLECTION}'")
        metrics.DEPS.labels("chromadb").set(1)
    except Exception as e:  # noqa: BLE001
        st.error(f"ChromaDB unreachable: {e}")
        metrics.DEPS.labels("chromadb").set(0)
    ok = llm_client.healthy()
    metrics.DEPS.labels("model_serving").set(1 if ok else 0)
    (st.success if ok else st.error)(f"MLflow model serving {'ready' if ok else 'not ready'}: "
                                      f"{llm_client.SERVING_URL}")
    st.caption("Model: Qwen2.5-1.5B-Instruct + LoRA (MLflow registry: p5-qwen-realestate)\n\n"
               "Embeddings: all-MiniLM-L6-v2")

st.title("⚖️ Punjab Property Act Assistant")
st.write("Ask about **The Punjab Protection of Ownership of Immovable Property Act 2025**. "
         "Answers come only from the Act and cite the section and page; other questions are refused.")

if "history" not in st.session_state:
    st.session_state.history = []

for turn in st.session_state.history:
    with st.chat_message("user"):
        st.write(turn["question"])
    with st.chat_message("assistant"):
        st.write(turn["answer"])
        if turn.get("citations"):
            st.markdown("**Citations:** " + "; ".join(c["label"] for c in turn["citations"]))
        st.caption(turn["meta"])

question = st.chat_input("e.g. What is the punishment for illegal possession?")
if question:
    with st.chat_message("user"):
        st.write(question)
    with st.chat_message("assistant"):
        t0 = time.perf_counter()
        try:
            with st.spinner("Retrieving from ChromaDB and asking Qwen (CPU, may take ~1 minute)..."):
                res = pipeline.answer(question, top_k=top_k, min_score=min_score, max_new_tokens=max_tokens)
        except Exception as e:  # noqa: BLE001
            res = {"error": str(e)}
        dt = time.perf_counter() - t0
        metrics.record(res, dt)
        if res.get("error"):
            st.error(f"Could not get an answer: {res['error']}")
        else:
            st.write(res["answer"])
            if res["refused"]:
                st.info("Refused: " + ("no relevant passage in the Act (best similarity "
                                       f"{res['best_score']:.2f} < {min_score:.2f})"
                                       if res["reason"] == "low_similarity" else
                                       "the model found no answer in the retrieved passages"))
            if res["citations"]:
                st.markdown("**Citations:** " + "; ".join(c["label"] for c in res["citations"]))
                with st.expander("Retrieved passages"):
                    for c in res["citations"]:
                        st.markdown(f"**{c['label']}** (similarity {c['score']:.2f})")
                        st.caption(c["snippet"] + " ...")
            meta = (f"retrieval {res['retrieval_s']:.2f}s · LLM {res['llm_s']:.1f}s · "
                    f"{res['generated_tokens']} tokens · best similarity {res['best_score']:.2f}")
            st.caption(meta)
            st.session_state.history.append({"question": question, "answer": res["answer"],
                                             "citations": res["citations"], "meta": meta})
