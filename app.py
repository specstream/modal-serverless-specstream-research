"""Modal app: fans SpecStream searches and page reads out across containers.

    modal secret create specstream SPECSTREAM_API_KEY=...
    modal run app.py --questions-file questions.txt --pages 3

Each call runs in its own container, at most `MAX_CONTAINERS` at once, so a list of 1,000 questions
is searched in parallel. A busy answer from SpecStream (503 with Retry-After) is waited out inside the
call; Modal retries a call that still fails, and a search that failed was never paid.
"""

import json

import modal

import research

MAX_CONTAINERS = 16

app = modal.App("specstream-research")
image = modal.Image.debian_slim(python_version="3.12").add_local_python_source("research", "specstream_client")
secrets = [modal.Secret.from_name("specstream")]
retries = modal.Retries(max_retries=2, backoff_coefficient=2.0, initial_delay=2.0)


@app.function(image=image, secrets=secrets, max_containers=MAX_CONTAINERS, retries=retries, timeout=120)
def search_one(q: str) -> dict:
    return research.search_one(q)


@app.function(image=image, secrets=secrets, max_containers=MAX_CONTAINERS, retries=retries, timeout=180)
def read_batch(urls: list[str], question: str) -> dict:
    return research.read_batch(urls, question)


@app.local_entrypoint()
def main(questions_file: str = "questions.txt", pages: int = 3, out: str = "answers.jsonl"):
    with open(questions_file, encoding="utf-8") as f:
        questions = f.read().splitlines()
    results = research.research(questions, pages, search_one.map, read_batch.map)
    with open(out, "w", encoding="utf-8") as f:
        for result in results:
            f.write(json.dumps(result, ensure_ascii=False) + "\n")
    total = sum(r["cost_usd"] for r in results)
    print(f"{len(results)} questions, {sum(len(r['pages']) for r in results)} pages read, ${total:.4f} -> {out}")
