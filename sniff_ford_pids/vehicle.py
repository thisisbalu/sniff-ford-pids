"""Vehicle identification, used to filter the name DB to the connected car.

The VIN is read with standard OBD-II Mode 09 PID 02 -- a read-only request, so it
honours the project's "don't interfere" guarantee. Model-year is derived from the
VIN's 10th character; model/engine remain user-supplied (deriving them reliably
from a VIN is out of scope and error-prone).
"""

from __future__ import annotations

import re
from dataclasses import dataclass

# VIN model-year codes (10th character). Cycles every 30 years; we map the
# current cycle (2010-2039), which covers all OBD-II Mode-22 era Fords.
_VIN_YEAR_CODES = {
    "A": 2010, "B": 2011, "C": 2012, "D": 2013, "E": 2014, "F": 2015, "G": 2016,
    "H": 2017, "J": 2018, "K": 2019, "L": 2020, "M": 2021, "N": 2022, "P": 2023,
    "R": 2024, "S": 2025, "T": 2026, "V": 2027, "W": 2028, "X": 2029, "Y": 2030,
    "1": 2031, "2": 2032, "3": 2033, "4": 2034, "5": 2035, "6": 2036, "7": 2037,
    "8": 2038, "9": 2039,
}

_VIN_RE = re.compile(r"[A-HJ-NPR-Z0-9]{17}")


@dataclass
class VehicleProfile:
    vin: "str | None" = None
    model: "str | None" = None
    engine: "str | None" = None
    year: "int | None" = None

    def describe(self) -> str:
        bits = [b for b in (str(self.year) if self.year else None, self.model, self.engine) if b]
        label = " ".join(bits) if bits else "unspecified vehicle"
        return f"{label} (VIN {self.vin})" if self.vin else label


def parse_vin(raw: str) -> "str | None":
    """Extract a VIN from an ELM response to Mode 09 PID 02."""
    compact = re.sub(r"[^0-9A-Fa-f]", "", raw).upper()
    idx = compact.find("4902")
    if idx == -1:
        return None
    payload = compact[idx + 4 :]
    if len(payload) % 2:
        payload = payload[:-1]
    try:
        decoded = bytes.fromhex(payload)
    except ValueError:
        return None
    text = "".join(chr(b) for b in decoded if 32 <= b < 127)
    match = _VIN_RE.search(text)
    return match.group(0) if match else None


def year_from_vin(vin: "str | None") -> "int | None":
    if not vin or len(vin) < 10:
        return None
    return _VIN_YEAR_CODES.get(vin[9].upper())


def build_profile(
    vin: "str | None" = None,
    *,
    model: "str | None" = None,
    engine: "str | None" = None,
    year: "int | None" = None,
) -> VehicleProfile:
    """Combine an optional VIN read with user-supplied overrides."""
    return VehicleProfile(
        vin=vin,
        model=model,
        engine=engine,
        year=year if year is not None else year_from_vin(vin),
    )
