"""Evaluate the keyword retriever on a small, hand-written initial query set.

Run:  python scripts/eval_retrieval.py
The result is stored as EvalRun(kind='retrieval') for the admin page.
"""
from __future__ import annotations

import json
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.services.retrieval import search  # noqa: E402

QUERY_FILE = ROOT / "data" / "processed" / "retrieval_queries.json"


def evaluate_retrieval(session, top_k: int = 3) -> dict:
    queries = json.loads(QUERY_FILE.read_text(encoding="utf-8"))
    rows = []
    latencies = []
    for item in queries:
        query = item["query"]
        expected = set(int(x) for x in item["expected_pages"])
        t0 = time.perf_counter()
        hits = search(session, query, top_k=top_k)
        latencies.append((time.perf_counter() - t0) * 1000)
        rank = None
        for i, hit in enumerate(hits, 1):
            if hit.page in expected:
                rank = i
                break
        rows.append({
            "query": query,
            "expected_pages": sorted(expected),
            "first_rank": rank,
            "first_hit_page": hits[rank - 1].page if rank else None,
            "hit_at_1": rank == 1,
            "hit_at_3": rank is not None and rank <= 3,
            "top_score": hits[0].score if hits else 0,
            "top_page": hits[0].page if hits else None,
            "top_citation": hits[0].citation if hits else "",
        })
    n = len(rows)
    summary = {
        "n": n,
        "top_k": top_k,
        "hit_at_1": round(sum(r["hit_at_1"] for r in rows) / n, 4) if n else 0,
        "hit_at_3": round(sum(r["hit_at_3"] for r in rows) / n, 4) if n else 0,
        "mrr": round(sum((1 / r["first_rank"]) for r in rows if r["first_rank"]) / n, 4) if n else 0,
        "latency_ms_median": round(statistics.median(latencies), 2) if latencies else 0,
        "note": "自建初版查询集；页码为预期相关页，不等于医学正确性或答案覆盖率。",
    }
    return {"summary": summary, "detail": {"rows": rows}}


if __name__ == "__main__":
    from app import create_app
    from app.db import db
    from app.models import EvalRun

    app = create_app()
    with app.app_context():
        result = evaluate_retrieval(db)
        db.add(EvalRun(kind="retrieval", summary_json=result["summary"], detail_json=result["detail"]))
        db.commit()
        print(json.dumps(result["summary"], ensure_ascii=False, indent=2))
        for row in result["detail"]["rows"]:
            print(("OK " if row["hit_at_1"] else "MISS"), row["query"], "expected", row["expected_pages"],
                  "got", row["first_hit_page"], "top", row["top_page"])
