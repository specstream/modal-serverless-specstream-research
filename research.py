"""Parallel web research with SpecStream: many questions searched at once, the best pages of each read.

    python research.py questions.txt --pages 3 > answers.jsonl      runs here, on a thread pool
    modal run app.py --questions-file questions.txt --pages 3        runs on Modal, one container per call

For each question: one fast search ($1 per 1,000), then its top pages read as Markdown in one
Extract call ($0.80 per 1,000 pages read). Each output line keeps every source URL.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor

import specstream_client as ss


def search_one(q: str) -> dict:
    data = ss.web_search(q[:2000], speed="fast", num=10)
    return {"q": q, "sources": ss.sources(data), "price_usd": float(data.get("price_usd") or 0)}


def read_batch(urls: list[str], question: str = "") -> dict:
    """Up to 20 pages in one call; with a question, each page keeps only the passages that answer it."""
    if not urls:
        return {"pages": [], "price_usd": 0.0}
    data = ss.extract(urls[:20], query=question or None, max_chars=4000 if question else None)
    return {"pages": ss.pages(data), "price_usd": float(data.get("price_usd") or 0)}


def research(questions: Iterable[str], pages: int = 3, search_all: Callable | None = None,
             read_all: Callable | None = None) -> list[dict]:
    """Fans out the searches, then the reads. search_all(questions) and read_all(url_lists, questions)
    run them: in order here by default, on a pool's map, or as Modal's .map across containers."""
    asked = list(dict.fromkeys(q.strip() for q in questions if q and q.strip()))
    found = list((search_all or (lambda qs: map(search_one, qs)))(asked))
    wanted = [[s["url"] for s in f["sources"][:pages]] for f in found]
    read = list((read_all or (lambda urls, qs: map(read_batch, urls, qs)))(wanted, asked))
    out = []
    for f, r in zip(found, read):
        out.append({
            "question": f["q"],
            "sources": f["sources"],
            "pages": [p for p in r["pages"] if p["status"] == "ok"],
            "unread": [p["url"] for p in r["pages"] if p["status"] != "ok"],
            "cost_usd": round(f["price_usd"] + r["price_usd"], 6),
        })
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Parallel web research with SpecStream")
    parser.add_argument("questions_file", help="one question per line, or '-' to read stdin")
    parser.add_argument("--pages", type=int, default=3, help="pages read per question (0 to 20)")
    parser.add_argument("--workers", type=int, default=8, help="calls at once")
    args = parser.parse_args(argv)
    lines = (sys.stdin if args.questions_file == "-" else open(args.questions_file, encoding="utf-8")).read().splitlines()
    with ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
        results = research(lines, max(0, min(args.pages, 20)),
                           lambda qs: pool.map(search_one, qs), lambda urls, qs: pool.map(read_batch, urls, qs))
    for result in results:
        print(json.dumps(result, ensure_ascii=False))
    total = sum(r["cost_usd"] for r in results)
    print(f"{len(results)} questions, {sum(len(r['pages']) for r in results)} pages read, ${total:.4f}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
