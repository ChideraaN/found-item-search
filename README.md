# found-item-search

A small REST API for lost-bag reports. You can create a report, fetch one by ID, and search reports by colour, bag form, shell, brand or weight. Built with FastAPI, Pydantic and PostgreSQL.

## Features

- `POST /reports` creates a bag report (201), or returns 409 if the `report_id` already exists
- `GET /reports/{report_id}` fetches one report, or returns 404
- `GET /reports` lists reports, with optional filters and pagination
- Input is validated with Pydantic, and the database adds its own constraints as a second check
- Integration tests run against a separate test database
- CI runs lint, type checks and tests on every push

## Tech stack

Python 3.12, FastAPI, Pydantic v2, psycopg 3, PostgreSQL 18, uv, pytest, ruff, pyright, Docker Compose, GitHub Actions

## Run it with Docker

1. Create a `.env` file in the project root (it is git-ignored, never commit it):

   ```
   PGUSER=postgres
   PGPASSWORD=choose-a-password
   PGDATABASE=bag_reports
   PGHOST=localhost
   PGPORT=5433
   ```

2. Start everything:

   ```
   docker compose up --build
   ```

3. Open http://localhost:8000/docs to try the API.

On first start, Postgres creates two databases, `bag_reports` (the app) and `bag_reports_test` (the tests), and loads `schema.sql` into both. This only runs on a fresh volume. To reset, run `docker compose down -v` and start again.

Port note: Postgres listens on 5432 inside the container and is published on 5433 on your machine, so it does not clash with a local Postgres.

## API

| Method | Path | Description |
| --- | --- | --- |
| POST | `/reports` | Create a report. 201 on success, 409 if the ID exists, 422 if the body is invalid |
| GET | `/reports/{report_id}` | Fetch one report. 404 if not found |
| GET | `/reports` | List reports with optional filters |

Filters on `GET /reports`: `colour`, `bag_form`, `shell`, `brand`, `weight_kg`. Filters combine with AND. Use `limit` and `offset` for paging.

Example:

```
GET /reports?colour=blue&bag_form=backpack&limit=10
```

Notes:
- Invalid values for `bag_form` or `shell` return 422.
- Unknown query parameters are ignored, not rejected.

## Run the tests

The tests need Postgres running with the `bag_reports_test` database (Docker Compose sets this up).

```
uv sync
uv run pytest
```

The test setup refuses to run against any database other than `bag_reports_test`, then empties and re-seeds the table before each test.

Checks that CI also runs:

```
uv run ruff check .
uv run ruff format --check .
uv run pyright
```

## Project layout

```
src/found_item_search/
  server.py      FastAPI routes
  models.py      Pydantic models
  database.py    SQL queries
tests/
  conftest.py    test database setup and fixtures
  test_database.py
schema.sql       table definition, used by Docker, tests and CI
docker/init-db.sql
Dockerfile
docker-compose.yml
```

## Design notes

- Queries are parameterised. Filter column names come from a fixed allow-list, so user input never becomes SQL.
- The schema is a single file reused by Docker, the tests and CI, so they cannot drift apart.

## Performance

`EXPLAIN ANALYZE` Output

# Before Index
"Limit  (cost=0.42..25.66 rows=100 width=42) (actual time=0.071..0.166 rows=100.00 loops=1)"
"  Buffers: shared hit=11"
"  ->  Index Scan using bag_reports_pkey on bag_reports  (cost=0.42..4239.42 rows=16793 width=42) (actual time=0.069..0.157 rows=100.00 loops=1)"
"        Filter: (colour = 'blue'::text)"
"        Rows Removed by Filter: 500"
"        Index Searches: 1"
"        Buffers: shared hit=11"
"Planning:"
"  Buffers: shared hit=37"
"Planning Time: 0.280 ms"
"Execution Time: 0.183 ms"

# After Index
"Limit  (cost=0.42..26.64 rows=100 width=42) (actual time=0.063..0.103 rows=100.00 loops=1)"
"  Buffers: shared hit=6 read=3"
"  ->  Index Scan using idx_bag_reports_colour_id on bag_reports  (cost=0.42..4231.98 rows=16140 width=42) (actual time=0.062..0.090 rows=100.00 loops=1)"
"        Index Cond: (colour = 'blue'::text)"
"        Index Searches: 1"
"        Buffers: shared hit=6 read=3"
"Planning:"
"  Buffers: shared hit=37 read=1"
"Planning Time: 0.417 ms"
"Execution Time: 0.135 ms"

## LLM extractor (Chapter 3)

Passengers describe lost bags in messy free text. The extractor turns that text into a validated, structured record using Claude, and goves a failure reason when it can't.

```
"My sister's red case arrived but mine is missing. Mine is a grey soft duffel, around 18 kilos"
-> {"colour": "grey", "bag_form": "duffel", "shell": "soft", "brand": null, "weight_kg": 18}
```

### How it works

1. **Empty input is rejected in code**, before any API call, so it costs nothing.
2. **Claude extracts the fields.** The passenger's text is wrapped in `<description>` tags and treated as data, never as instructions.
3. **The reply is checked:** the stop reason must be a normal finish, the reply must be valid JSON, and out-of-range weights (0 or below, or over 32 kg) are set to null in code.
4. **Pydantic validates the bag.** Colour and bag form are required; shell, brand and weight are optional.
5. **Some failures are retried**, with the model's bad reply and the exact error sent back so it can correct itself.

Every call returns one `ExtractionResult` with the bag (or none), a failure reason, and the total tokens and cost across all attempts.

| Failure reason | Meaning | Retried? |
| --- | --- | --- |
| `empty_input` | Blank description | No (no API call made) |
| `unwanted_stop_reason` | The reply was cut off or stopped early | No |
| `invalid_json` | The reply wasn't valid JSON | Up to 2 times |
| `disallowed_value` | A value outside the allowed list, e.g. `bag_form: "holdall"` | Once |
| `invalid_bag` | A required field (colour or bag form) is missing | No, only the passenger can supply it |
| `not_a_bag` | The text isn't about a lost bag | No |
| `multiple_bags` | More than one lost bag described | No, ask for one bag at a time |

### Results

Model: Claude Haiku, thinking off. Evaluated on a labelled set of 49 cases (37 bags, 12 expected failures), including typos, unit conversions, hedged details, distractors, other languages and prompt injection attempts.

| Set | Colour | Bag form | Shell | Brand | Weight | Failure cases | Cost per run |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Main set (49 cases) | 100% | 100% | 100% | 100% | 100% | 12/12 | $0.0057 (about $0.00012 per case) |
| Held-out set (20 unseen cases, 3 runs) | 100% | 100% | 100% | 100% | 94.7% to 100% | 1/1 | $0.0026 to $0.0028 |

The held-out cases were written after tuning and never used to change the prompt, so they test whether the extractor generalises. The only miss across three runs was "twelve kilos and a bit", which is deliberately vague (expected answer: no weight).

How the score got there:

| Run | Change | Result |
| --- | --- | --- |
| 1 | First full run | 91.9% to 94.6% per field |
| 2 | Fixed a two-colour expected answer and the 32 kg boundary | 89.2%: four cases returned no bag |
| 3 | Moved the weight range check from the prompt into code; narrowed the multiple-bags rule to lost bags | 100% |
| 4 | Added retries | Failure cases fell to 83.3%: retrying a missing colour pushed the model to invent one |
| 7 | Only retry values that are present but not allowed | 100%, cost back to $0.0057 |

### Key design decisions

- **Rules the code can check, the code checks.** The model was unreliable at enforcing the weight range, so code nulls out-of-range weights before validation. The validator stays strict, so `POST /reports` still rejects bad weights with a 422.
- **Retry only what a correction can fix.** Pydantic's error type decides: a `literal_error` (value not allowed) is retried; a `value_error` (required field empty) is not, because the model can't know what the passenger never said.
- **Feed the error back.** A retry sends the model's own reply plus the validation error, rather than asking again blindly.
- **Don't guess.** Brand is null when the passenger is unsure or names two brands. Printed characters (Barbie, Elsa) are not brands. Shell is only set when stated. Estimates like "around 18 kilos" are kept; "twelve and a bit" is not, because it means more than 12.
- **Thinking off.** Turning thinking off halved the output cost. The one regression (inferring a hard shell from "4 wheels") was fixed with a narrow prompt rule.
- **Cost is dominated by the prompt.** About 850 of roughly 900 tokens per call are the fixed system prompt, which makes prompt caching a good next step.

### Run it

Add your Anthropic API key to `.env`:

```
CLAUDE_API_KEY=your-key
```

Run the eval (calls the real API, costs under a cent):

```
uv run python src/found_item_search/evals/scorer.py
```

Run the tests (the API is mocked, so no key or cost is needed, and they run in CI):

```
uv run pytest
```

The 13 mocked tests cover every failure reason, out-of-range weights, and both retry paths, including that the retry sends the bad reply and the error, stops at its limit, and adds up tokens and cost across attempts.

### Limitations and next steps

- One bag per report; multiple bags are rejected rather than split.
- Characters and prints are dropped instead of stored in a separate "markings" field.
- No per-field confidence, so "maybe 10 kg" is stored as 10.
- Prompt caching on the fixed system prompt is not yet tried.