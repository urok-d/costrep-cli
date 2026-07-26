# costrep-cli

Aggregate `usage.jsonl` exports from an LLM proxy into per-day, per-model spend tables.
Records are merged into a local SQLite database, so repeated runs accumulate instead of
double counting.

```
python src/costrep.py usage.jsonl --prices prices.json --db costrep.db
```

```
day         model                input   output   cost_usd
2024-05-01  claude-haiku         18200     4100     0.0310
2024-05-01  gpt-4o-mini          94000    21000     0.0267
2024-05-02  gpt-4o-mini         150000    38000     0.0453
total                         262200    63100     0.1030
```

## Input format

One JSON object per line:

```json
{"timestamp": "2024-05-01T09:12:00Z", "model": "gpt-4o-mini", "input_tokens": 1200, "output_tokens": 380}
```

`timestamp` and `model` are required. Timestamps may carry an offset or `Z`; the day bucket
is always UTC. Missing token counts default to zero.

## Price sheet

`prices.json` maps a model name to dollars per million tokens:

```json
{"gpt-4o-mini": {"input_per_mtok": 0.15, "output_per_mtok": 0.6}}
```

A model without an entry still appears in the table with cost `-` and is listed under the
table as unpriced, so gaps in the sheet are visible instead of silently costing zero.

## Options

| flag | default | meaning |
| --- | --- | --- |
| `usage` | required | jsonl file of usage records |
| `--prices` | required | json price sheet |
| `--db` | `costrep.db` | sqlite file that accumulates totals |
| `--json` | off | print rows, totals and unpriced models as json |

## How it works

1. `load_usage` parses each line and converts the timestamp to a UTC day bucket.
2. `store.add_usage` upserts `(day, model)` rows, adding token counts to existing totals.
3. `build_report` multiplies tokens by the per-million rates and rounds to six decimals.
4. `format_table` prints the rows, a total line and any unpriced models.

## Project layout

```
src/costrep.py      cli, parsing, report rendering
src/store.py        sqlite schema and queries
tests/              unittest suites for cli and store
prices.json         example price sheet
```

## Development

```
python -m unittest discover -s tests -v
```

## Limitations

- Cost is computed at report time; changing the sheet changes past reports.
- Only input and output tokens are priced, cached reads and batch discounts are ignored.
- The database is single-writer; run one import at a time.

MIT licensed, see `LICENSE`.
