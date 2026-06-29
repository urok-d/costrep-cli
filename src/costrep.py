"""Aggregate token usage logs into per-day and per-model cost tables."""

import argparse
import json
import sys
from datetime import datetime, timezone

import store

MICRO = 1_000_000.0


def parse_day(value):
    """Convert an ISO timestamp into a UTC day bucket."""
    text = value.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        stamp = datetime.fromisoformat(text)
    except ValueError as exc:
        raise ValueError(f"bad timestamp: {value}") from exc
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=timezone.utc)
    return stamp.astimezone(timezone.utc).date().isoformat()


def parse_usage_line(line):
    """Parse one JSONL record, returning None for blank lines."""
    text = line.strip()
    if not text:
        return None
    try:
        record = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValueError(f"invalid usage json: {exc}") from exc
    for field in ("timestamp", "model"):
        if field not in record:
            raise ValueError(f"usage line missing {field}")
    return {
        "day": parse_day(str(record["timestamp"])),
        "model": str(record["model"]),
        "input_tokens": int(record.get("input_tokens", 0)),
        "output_tokens": int(record.get("output_tokens", 0)),
    }


def load_usage(path):
    """Read a jsonl usage file into normalised records."""
    records = []
    with open(path, encoding="utf-8") as handle:
        for number, line in enumerate(handle, start=1):
            try:
                record = parse_usage_line(line)
            except ValueError as exc:
                raise ValueError(f"{path}:{number}: {exc}") from exc
            if record is not None:
                records.append(record)
    return records


def load_prices(path):
    """Read the model price sheet from json."""
    with open(path, encoding="utf-8") as handle:
        payload = json.load(handle)
    if not isinstance(payload, dict):
        raise ValueError("prices file must map model names to rates")
    prices = {}
    for model, rates in payload.items():
        if "input_per_mtok" not in rates or "output_per_mtok" not in rates:
            raise ValueError(f"price entry for {model} needs input_per_mtok and output_per_mtok")
        prices[str(model)] = {
            "input_per_mtok": float(rates["input_per_mtok"]),
            "output_per_mtok": float(rates["output_per_mtok"]),
        }
    return prices


def row_cost(row, prices):
    """Return the dollar cost of one usage row, or None when unpriced."""
    rates = prices.get(row["model"])
    if rates is None:
        return None
    return (
        row["input_tokens"] / MICRO * rates["input_per_mtok"]
        + row["output_tokens"] / MICRO * rates["output_per_mtok"]
    )


def build_report(rows, prices):
    """Attach costs to usage rows and collect models without prices."""
    report = []
    unpriced = set()
    for row in rows:
        cost = row_cost(row, prices)
        if cost is None:
            unpriced.add(row["model"])
        report.append(
            {
                "day": row["day"],
                "model": row["model"],
                "input_tokens": row["input_tokens"],
                "output_tokens": row["output_tokens"],
                "cost_usd": round(cost, 6) if cost is not None else None,
            }
        )
    return report, sorted(unpriced)


def totals(report):
    """Sum tokens and cost across a report."""
    return {
        "input_tokens": sum(item["input_tokens"] for item in report),
        "output_tokens": sum(item["output_tokens"] for item in report),
        "cost_usd": round(sum(item["cost_usd"] or 0.0 for item in report), 6),
    }


def format_table(report, unpriced):
    """Render the report as a fixed width text table."""
    lines = [f"{'day':<12}{'model':<20}{'input':>10}{'output':>10}{'cost_usd':>12}"]
    for item in report:
        cost = "-" if item["cost_usd"] is None else f"{item['cost_usd']:.4f}"
        lines.append(
            f"{item['day']:<12}{item['model']:<20}"
            f"{item['input_tokens']:>10}{item['output_tokens']:>10}{cost:>12}"
        )
    summary = totals(report)
    lines.append(
        f"{'total':<12}{'':<20}{summary['input_tokens']:>10}"
        f"{summary['output_tokens']:>10}{summary['cost_usd']:>12.4f}"
    )
    if unpriced:
        lines.append("")
        lines.append("no prices for: " + ", ".join(unpriced))
    return "\n".join(lines)


def parse_args(argv):
    parser = argparse.ArgumentParser(prog="costrep", description=__doc__)
    parser.add_argument("usage", help="jsonl file with timestamp, model and token counts")
    parser.add_argument("--prices", required=True, help="json file mapping model to per-million rates")
    parser.add_argument("--db", default="costrep.db", help="sqlite file used to accumulate totals")
    parser.add_argument("--since", help="only report days on or after this ISO date")
    parser.add_argument("--json", action="store_true", help="print the report as json")
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    try:
        records = load_usage(args.usage)
        prices = load_prices(args.prices)
    except (OSError, ValueError) as exc:
        print(f"costrep: {exc}", file=sys.stderr)
        return 2
    conn = store.connect(args.db)
    try:
        store.replace_prices(conn, prices)
        store.add_usage(conn, records)
        rows = store.fetch_usage(conn, since=args.since)
        merged = store.fetch_prices(conn)
    finally:
        conn.close()
    report, unpriced = build_report(rows, merged)
    if args.json:
        print(json.dumps({"rows": report, "totals": totals(report), "unpriced": unpriced}, indent=2))
    else:
        print(format_table(report, unpriced))
    return 0


if __name__ == "__main__":
    sys.exit(main())
