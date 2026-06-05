"""Output formatting for scan results: table, CSV, and JSON."""

from __future__ import annotations

import csv
import io
import json

from .scanner import ScanResult

_FIELDS = ["pid", "short_name", "long_name", "units", "confidence", "source_model", "availability"]


def _row(result: ScanResult) -> "dict[str, str]":
    d = result.pid_def
    return {
        "pid": d.mode_and_pid,
        "short_name": d.short_name,
        "long_name": d.long_name,
        "units": d.units,
        "confidence": result.confidence,
        "source_model": d.source_model,
        "availability": result.availability.value,
    }


def to_table(results: "list[ScanResult]") -> str:
    rows = [_row(r) for r in results]
    headers = ["PID", "Name", "Description", "Units", "Confidence", "Source"]
    keys = ["pid", "short_name", "long_name", "units", "confidence", "source_model"]
    if not rows:
        return "(no PIDs to show)"

    widths = [len(h) for h in headers]
    for row in rows:
        for i, key in enumerate(keys):
            widths[i] = max(widths[i], len(row[key]))

    def fmt(values: "list[str]") -> str:
        return "  ".join(v.ljust(widths[i]) for i, v in enumerate(values))

    lines = [fmt(headers), fmt(["-" * w for w in widths])]
    lines.extend(fmt([row[k] for k in keys]) for row in rows)
    return "\n".join(lines)


def to_csv(results: "list[ScanResult]") -> str:
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=_FIELDS)
    writer.writeheader()
    for result in results:
        writer.writerow(_row(result))
    return buffer.getvalue()


def to_json(results: "list[ScanResult]") -> str:
    return json.dumps([_row(r) for r in results], indent=2)


FORMATTERS = {"table": to_table, "csv": to_csv, "json": to_json}
