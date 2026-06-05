"""PID definition database: load Torque-Pro-compatible CSV and filter by vehicle.

The bundled ``data/ford_pcm_pids.csv`` is a best-effort, community-sourced list.
Because Ford reuses DIDs differently across model/year/engine (and even assembly
plant), a name here is a *likely* label, not a guarantee. The car itself (Mode-22
discovery) is the only ground truth for which PIDs are present.

The loader accepts both this project's extended schema and a raw Torque Pro
export, so community lists can be dropped in with little or no massaging.

Torque columns:  Name, ShortName, ModeAndPID, Equation, Min Value, Max Value, Units, OBD Header
Extended adds:   source_model, source_url, extended_only
"""

from __future__ import annotations

import csv
import os
from dataclasses import dataclass

DEFAULT_DB_PATH = os.path.join(os.path.dirname(__file__), "data", "ford_pcm_pids.csv")

# Map many possible CSV header spellings onto our field names.
_COLUMN_ALIASES = {
    "modeandpid": "mode_and_pid",
    "mode_and_pid": "mode_and_pid",
    "pid": "mode_and_pid",
    "shortname": "short_name",
    "short_name": "short_name",
    "name": "long_name",
    "long_name": "long_name",
    "longname": "long_name",
    "description": "long_name",
    "units": "units",
    "unit": "units",
    "equation": "equation",
    "formula": "equation",
    "obd header": "header",
    "obdheader": "header",
    "header": "header",
    "source_model": "source_model",
    "source": "source_model",
    "source_url": "source_url",
    "url": "source_url",
    "extended_only": "extended_only",
}

_TRUE = {"1", "true", "yes", "y", "t"}


@dataclass
class PidDef:
    mode_and_pid: str
    short_name: str = ""
    long_name: str = ""
    units: str = ""
    equation: str = ""
    header: str = ""
    source_model: str = ""
    source_url: str = ""
    extended_only: bool = False

    @property
    def service(self) -> str:
        return self.mode_and_pid[:2]

    @property
    def did(self) -> str:
        return self.mode_and_pid[2:]


@dataclass
class FilteredDefs:
    """Definitions split by how well they match the connected vehicle."""

    matching: "list[PidDef]"  # name came from a list for this platform
    other: "list[PidDef]"  # cross-model guess (lower confidence)

    def in_scan_order(self) -> "list[tuple[PidDef, str]]":
        """Yield (def, confidence) with matching platform PIDs probed first."""
        return [(d, "match") for d in self.matching] + [(d, "cross-model") for d in self.other]


def _normalize_row(row: "dict[str, str]") -> "dict[str, str]":
    out: "dict[str, str]" = {}
    for key, value in row.items():
        if key is None:
            continue
        field = _COLUMN_ALIASES.get(key.strip().lower())
        if field and value is not None:
            out[field] = value.strip()
    return out


def load_defs(path: str = DEFAULT_DB_PATH) -> "list[PidDef]":
    """Load PID definitions from a CSV file."""
    defs: "list[PidDef]" = []
    with open(path, newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        for raw_row in reader:
            row = _normalize_row(raw_row)
            mode_and_pid = row.get("mode_and_pid", "").replace(" ", "").upper()
            if not mode_and_pid or mode_and_pid.startswith("#"):
                continue
            defs.append(
                PidDef(
                    mode_and_pid=mode_and_pid,
                    short_name=row.get("short_name", ""),
                    long_name=row.get("long_name", ""),
                    units=row.get("units", ""),
                    equation=row.get("equation", ""),
                    header=row.get("header", "").upper(),
                    source_model=row.get("source_model", ""),
                    source_url=row.get("source_url", ""),
                    extended_only=row.get("extended_only", "").lower() in _TRUE,
                )
            )
    return defs


def filter_by_vehicle(
    defs: "list[PidDef]",
    *,
    model: "str | None" = None,
    engine: "str | None" = None,
    year: "int | None" = None,
) -> FilteredDefs:
    """Partition defs into platform-matching vs cross-model guesses.

    With no vehicle hints, everything is treated as cross-model (we still scan,
    but every name is flagged low-confidence).
    """
    tokens = [t.lower() for t in (model, engine, str(year) if year else None) if t]
    if not tokens:
        return FilteredDefs(matching=[], other=list(defs))

    matching: "list[PidDef]" = []
    other: "list[PidDef]" = []
    for d in defs:
        haystack = d.source_model.lower()
        if any(tok in haystack for tok in tokens):
            matching.append(d)
        else:
            other.append(d)
    return FilteredDefs(matching=matching, other=other)
