"""
Minimal eval harness — no external RAGAS dependency (keeps this runnable
offline/cheaply). Scores three things per labeled example:

  context_recall   - did retrieval pull back the doc(s) it should have?
  faithfulness      - reuses the same LLM-judge check as rag.py's
                       post-generation faithfulness pass
  keyword_hit       - crude sanity check that expected key facts appear
                       in the answer (cheap, no LLM call needed)

Edit eval_set.json with real Q&A pairs from your documents, then run:
    python -m eval.run_eval
"""
import json
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.services.rag import query_compliance  # noqa: E402


def load_eval_set(path="eval/eval_set.json"):
    with open(path) as f:
        return json.load(f)


def keyword_hit_rate(answer: str, expected_keywords: list[str]) -> float:
    if not expected_keywords:
        return 1.0
    answer_lower = answer.lower()
    hits = sum(1 for kw in expected_keywords if kw.lower() in answer_lower)
    return hits / len(expected_keywords)


def context_recall(sources: list[dict], expected_doc_names: list[str]) -> float:
    if not expected_doc_names:
        return 1.0
    retrieved_names = {s.get("doc_name") for s in sources}
    hits = sum(1 for d in expected_doc_names if d in retrieved_names)
    return hits / len(expected_doc_names)


def run():
    eval_set = load_eval_set()
    results = []
    for case in eval_set:
        result = query_compliance(case["question"], session_id=None)
        answer = result["answer"]
        sources = result["sources"]

        kw_score = keyword_hit_rate(answer, case.get("expected_keywords", []))
        recall_score = context_recall(sources, case.get("expected_docs", []))
        faithfulness = result.get("faithfulness", {}) or {}

        results.append({
            "question": case["question"],
            "keyword_hit_rate": round(kw_score, 2),
            "context_recall": round(recall_score, 2),
            "faithfulness_grounded": faithfulness.get("grounded"),
            "answer_preview": answer[:150],
        })

    print(json.dumps(results, indent=2))

    avg_kw = sum(r["keyword_hit_rate"] for r in results) / len(results)
    avg_recall = sum(r["context_recall"] for r in results) / len(results)
    print(f"\n=== SUMMARY ===")
    print(f"Avg keyword hit rate: {avg_kw:.2f}")
    print(f"Avg context recall:   {avg_recall:.2f}")


if __name__ == "__main__":
    run()
