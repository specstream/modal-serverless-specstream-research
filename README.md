# Serverless parallel web research on Modal with SpecStream

Research hundreds of questions at once: [Modal](https://modal.com) fans the calls out across containers, [SpecStream](https://specstream.ai/search-api?src=gh-modal) searches the live web and reads the best pages as Markdown, and every answer line keeps its source URLs.

```bash
pip install -r requirements.txt
modal secret create specstream SPECSTREAM_API_KEY=...     # https://specstream.ai/workspace, $2 of credit with no card
modal run app.py --questions-file questions.txt --pages 3
```

It ends with a line like this one, for 3 questions with 3 pages read each:

```
3 questions, 9 pages read, $0.0102 -> answers.jsonl
```

For each question, [`app.py`](app.py) runs one search in its own container (`search_one.map`), then reads that question's top pages in one Extract call (`read_batch.map`), at most 16 containers at once. Each line of `answers.jsonl` holds the question, its ranked `sources` (url, title, site, snippet, published), the `pages` read (url, title, published, text), the `unread` URLs (blocked or missing pages) and its `cost_usd`.

| Step | SpecStream call | Price |
|---|---|---|
| `search_one` | `POST /v1/web-search`, fast tier, 10 results | $1 per 1,000 questions |
| `read_batch` | `POST /v1/extract`, the top pages with the question as the query, so each page keeps the passages that answer it | $0.80 per 1,000 pages read |

1,000 questions with 3 pages each cost $1 for the searches and $2.40 for the pages.

## Rate safe fan out

* When the account has used its calls for the minute, SpecStream answers 503 with `Retry-After`; the call waits that long and sends again, inside its container.
* A call that still fails is retried by Modal (`modal.Retries`, twice, with backoff). A search that failed was never paid, and an extract retry carries the same `Idempotency-Key`, so a page is paid once.
* `MAX_CONTAINERS` in [`app.py`](app.py) caps how many calls run at once.

## Without Modal

[`research.py`](research.py) is the same pipeline on a local thread pool, with only the standard library:

```bash
export SPECSTREAM_API_KEY=...
python research.py questions.txt --pages 3 --workers 8 > answers.jsonl
```

## Test

```bash
python -m unittest discover -s tests -v
```

The tests run the pipeline against a local stand-in for the SpecStream API ([`tests/mock_specstream.py`](tests/mock_specstream.py)): in order and on a pool shaped like Modal's `.map`, with repeated and blank questions, sources with null title and date, a question with no sources (and so no read), a blocked page listed as unread, a 503 sent again, a made up key refused with 401, and the command line writing JSON lines. With `modal` installed they also load [`app.py`](app.py) and check its two functions and entrypoint. They need no key, no Modal account, and spend nothing. Tested with modal 1.7.0 on Python 3.12.

## Prices

| | Price |
|---|---|
| Fast search (`speed: "fast"`), up to 10 results | $1 per 1,000 searches, 937 ms median over 6,548 live calls in the 7 days to December 1, 2026 |
| Default search, with a cited answer when the question has one | $5 per 1,000 searches |
| Extract, a page read as Markdown | $0.80 per 1,000 pages read |
| Free credit on sign up | $2, which is 2,000 fast searches or 2,500 pages read, no card |
| [Monthly Pro Pass](https://specstream.ai/v1/billing/credit-plans/checkout?plan=starter) | $49 a month: 5,000 ready list rows a month and $49 of API credit |

SpecStream is the live web data engine: first on WideSearch and 99 on SimpleQA Verified ([benchmarks](https://specstream.ai/benchmarks)).

## Links

* Modal: [modal.com/docs](https://modal.com/docs)
* Search API: [specstream.ai/search-api](https://specstream.ai/search-api)
* Extract API: [specstream.ai/extract-api](https://specstream.ai/extract-api)
* API reference: [specstream.ai/docs/api](https://specstream.ai/docs/api)
* Prices: [specstream.ai/pricing](https://specstream.ai/pricing)
* Get a key: [specstream.ai/workspace](https://specstream.ai/workspace)

## Related data and plans

* Side by side: [SerpApi alternative](https://specstream.ai/alternatives/serpapi), [Exa alternative](https://specstream.ai/alternatives/exa), [Tavily alternative](https://specstream.ai/alternatives/tavily), [Firecrawl alternative](https://specstream.ai/alternatives/firecrawl)
* Open samples with DOIs: [SpecStream tools](https://zenodo.org/records/23904369) and [Open Web Authority 100K](https://zenodo.org/records/24798026)
* API reference, quickstarts and the MCP server: [specstream.ai/docs](https://specstream.ai/docs)
* Every request ready to run in Postman: [SpecStream API collection](https://www.postman.com/specstream-9463290/specstream/collection/b1o0cmn/specstream-api)
* Ready datasets searched in plain words: [dataset finder](https://specstream.ai/tools/dataset-finder)
* Current offers: [specstream.ai/deals](https://specstream.ai/deals)
* Monthly plans: Starter $49, Growth $199 and Scale $499, each fee paid back as API credit; Enterprise from $2,500 a month. Every new account starts with $2 of credit, no card: [specstream.ai/pricing](https://specstream.ai/pricing)

## License

MIT
