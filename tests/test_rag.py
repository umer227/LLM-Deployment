"""Unit tests of the RAG logic (no model / no network needed)."""
from pathlib import Path

import pytest

from rag import llm_client, pdf_loader, pipeline, prompting

PDF = Path(__file__).resolve().parents[1] / "data" / "realestate.pdf"


@pytest.fixture(scope="module")
def chunks():
    return [c.to_dict() for c in pdf_loader.load_chunks(PDF)]


def test_every_active_section_is_indexed(chunks):
    sections = {c["section"] for c in chunks}
    for s in ["1", "2", "3", "4", "5", "7", "8", "9", "10", "11", "13", "15", "16", "18", "19", "20",
              "23", "24", "25", "26", "27"]:
        assert s in sections, f"section {s} missing"


@pytest.mark.parametrize("section,page", [("4", 3), ("5", 3), ("7", 4), ("9", 5), ("11", 6), ("19", 9), ("27", 10)])
def test_section_pages(chunks, section, page):
    assert page in {c["page"] for c in chunks if c["section"] == section}


def test_old_substituted_text_is_not_indexed(chunks):
    text = " ".join(c["text"] for c in chunks)
    assert "Dispute Resolution Committee.– (1) A complaint received" not in text
    assert "The Punjab Laws" not in text
    assert "ten million rupees" in text          # current section 4 wording


def test_chunks_have_ids_and_reasonable_size(chunks):
    assert len({c["id"] for c in chunks}) == len(chunks)
    assert all(25 <= len(c["text"]) <= 1000 for c in chunks)


HITS = [
    {"text": "An accused who ... imprisonment ... ten years", "section": "4", "heading": "Illegal possession",
     "page": 3, "score": 0.71},
    {"text": "Any person who attempts ...", "section": "5", "heading": "Punishment for attempt, abetment, etc",
     "page": 3, "score": 0.52},
    {"text": "duplicate of section 4", "section": "4", "heading": "Illegal possession", "page": 3, "score": 0.40},
    {"text": "unrelated", "section": "25", "heading": "Power to make rules", "page": 10, "score": 0.10},
]


def test_format_context_labels_section_and_page():
    ctx = prompting.format_context(HITS[:2])
    assert "[Section 4 - Illegal possession, page 3]" in ctx
    assert "[Section 5 - Punishment for attempt, abetment, etc, page 3]" in ctx


def test_citations_deduplicated_and_filtered():
    cites = prompting.citations(HITS, min_score=0.3)
    assert [(c["section"], c["page"]) for c in cites] == [("4", 3), ("5", 3)]


def test_refusal_rule():
    assert prompting.should_refuse([], 0.3)
    assert prompting.should_refuse([HITS[3]], 0.3)
    assert not prompting.should_refuse(HITS, 0.3)
    assert prompting.is_refusal(prompting.REFUSAL)
    assert not prompting.is_refusal("Imprisonment up to ten years. [Section 4, page 3]")


def test_refusal_text_matches_model():
    from p5_model.qwen_pyfunc import REFUSAL
    assert REFUSAL == prompting.REFUSAL


def test_pipeline_refuses_without_calling_model():
    called = []
    res = pipeline.answer("capital of France?", search=lambda q, k: [HITS[3]],
                          generate=lambda *a: called.append(a))
    assert res["refused"] and res["reason"] == "low_similarity" and not called


def test_pipeline_answer_with_citations():
    res = pipeline.answer("punishment for illegal possession?", search=lambda q, k: HITS[:2],
                          generate=lambda q, c, m: {"answer": "Up to ten years. [Section 4, page 3]",
                                                    "refused": False, "generated_tokens": 9})
    assert not res["refused"]
    assert res["citations"][0]["label"].startswith("Section 4")


def test_pipeline_marks_model_refusal():
    res = pipeline.answer("q", search=lambda q, k: HITS[:2],
                          generate=lambda q, c, m: {"answer": prompting.REFUSAL, "refused": True})
    assert res["refused"] and res["reason"] == "model" and res["citations"] == []


def test_serving_payload_roundtrip():
    p = llm_client.build_payload("q?", "ctx", 64)
    assert p == {"dataframe_records": [{"question": "q?", "context": "ctx", "max_new_tokens": 64}]}
    out = llm_client.parse_response({"predictions": [{"answer": "a", "refused": False}]})
    assert out["answer"] == "a"
    with pytest.raises(ValueError):
        llm_client.parse_response({"predictions": ["no dict"]})


def test_pyfunc_refuses_empty_context_without_loading_model():
    import pandas as pd
    from p5_model.qwen_pyfunc import QwenRagModel
    m = QwenRagModel()
    m.cfg = {"max_new_tokens": 32}
    out = m.predict(None, pd.DataFrame([{"question": "anything", "context": ""}]))
    assert out[0]["refused"] and out[0]["generated_tokens"] == 0


def test_pyfunc_artifact_path_windows_separators(tmp_path):
    """A model logged on Windows stores 'artifacts\\config.json'; the Linux server must find it."""
    from p5_model.qwen_pyfunc import artifact_path
    (tmp_path / "artifacts").mkdir()
    (tmp_path / "artifacts" / "config.json").write_text("{}")
    win = str(tmp_path) + "/artifacts\\config.json"

    class Ctx:
        artifacts = {"config": win}
    p = artifact_path(Ctx, "config")
    import os
    assert os.path.exists(p)
