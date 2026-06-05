"""ELM327 / STN driver: adapter init, Mode-22 requests, and response parsing.

Response classification works by pattern-matching the echoed PID in the
whitespace-stripped hex, which is robust whether or not the adapter includes CAN
headers / ISO-TP PCI bytes:

* positive  -> contains ``62`` + DID  (e.g. ``6211C6``)        -> PRESENT
* negative  -> contains ``7F22`` + NRC (e.g. ``7F2231``)       -> ABSENT
* NRC 0x78  -> responsePending                                  -> PENDING
"""

from __future__ import annotations

import re
import time
from dataclasses import dataclass, field
from enum import Enum

from . import safety
from .transport import Transport

DEFAULT_PCM_HEADER = "7E0"  # physical request address for the powertrain module

# Strings the ELM emits instead of a hex response.
_ERROR_TOKENS = (
    "UNABLE TO CONNECT",
    "BUFFER FULL",
    "CAN ERROR",
    "BUS ERROR",
    "DATA ERROR",
    "STOPPED",
    "NO DATA",
    "ERROR",
)


class Availability(Enum):
    PRESENT = "present"
    ABSENT = "absent"
    PENDING = "pending"
    NO_DATA = "no_data"
    SKIPPED = "skipped"
    ERROR = "error"


@dataclass
class ParsedResponse:
    availability: Availability
    data_bytes: bytes = b""
    raw: str = ""
    detail: str = ""


class ElmError(Exception):
    """Raised for adapter-level failures during init."""


def format_request(mode_and_pid: str) -> str:
    """``"2211C6"`` -> ``"22 11 C6"`` (spaced for readability; ELM accepts either)."""
    compact = mode_and_pid.replace(" ", "").upper()
    return " ".join(compact[i : i + 2] for i in range(0, len(compact), 2))


def _compact_hex(raw: str) -> str:
    return re.sub(r"[^0-9A-F]", "", raw.upper())


def _safe_unhex(data_hex: str) -> bytes:
    if len(data_hex) % 2:
        data_hex = data_hex[:-1]
    try:
        return bytes.fromhex(data_hex)
    except ValueError:
        return b""


def parse_response(raw: str, mode_and_pid: str) -> ParsedResponse:
    """Classify an ELM response to a Mode-22 request for ``mode_and_pid``."""
    pid = mode_and_pid.replace(" ", "").upper()
    service, did = pid[:2], pid[2:]
    positive = f"{int(service, 16) + 0x40:02X}{did}"  # 22 11 C6 -> 6211C6
    negative = f"7F{service}"  # -> 7F22

    upper = raw.upper()
    compact = _compact_hex(raw)

    # Positive first: a negative response never contains the 62+DID echo, but a
    # positive payload could coincidentally contain 7F22 bytes.
    idx = compact.find(positive)
    if idx != -1:
        data = _safe_unhex(compact[idx + len(positive) :])
        return ParsedResponse(Availability.PRESENT, data, raw)

    idx = compact.find(negative)
    if idx != -1:
        nrc = compact[idx + 4 : idx + 6]
        if nrc == "78":
            return ParsedResponse(Availability.PENDING, raw=raw, detail="responsePending (0x78)")
        return ParsedResponse(Availability.ABSENT, raw=raw, detail=f"negative response NRC 0x{nrc}")

    for token in _ERROR_TOKENS:
        if token in upper:
            avail = Availability.NO_DATA if token == "NO DATA" else Availability.ERROR
            return ParsedResponse(avail, raw=raw, detail=token)

    return ParsedResponse(Availability.NO_DATA, raw=raw, detail="no recognizable response")


class ElmDriver:
    """Drives an ELM327/STN adapter over a :class:`Transport`."""

    def __init__(
        self,
        transport: Transport,
        *,
        extended_session: bool = False,
        timeout: float = 5.0,
    ) -> None:
        self._t = transport
        self._extended = extended_session
        self._timeout = timeout
        self._current_header: "str | None" = None
        self._in_extended_session = False

    # -- low level ---------------------------------------------------------
    def _command(self, command: str, *, timeout: "float | None" = None) -> str:
        self._t.write((command + "\r").encode("ascii"))
        return self._t.read_until_prompt(timeout or self._timeout)

    def send_obd(self, request: str) -> str:
        """Send a raw OBD/UDS request after the safety guard approves it."""
        safety.assert_allowed(request, extended_session=self._extended)
        return self._command(request)

    # -- setup -------------------------------------------------------------
    def initialize(self) -> None:
        """Reset and configure the adapter for ISO 15765-4 CAN @ 500k, headers on."""
        for command in ("ATZ", "ATE0", "ATL0", "ATS0", "ATH1", "ATSP6"):
            self._command(command)

    def set_header(self, header: str) -> None:
        header = header.upper()
        if header != self._current_header:
            self._command(f"ATSH{header}")
            self._current_header = header

    # -- extended session (opt-in only) -----------------------------------
    def enter_extended_session(self) -> ParsedResponse:
        raw = self.send_obd("10 03")
        self._in_extended_session = True
        return parse_response(raw, "1003")

    def tester_present(self) -> None:
        self.send_obd("3E 00")

    # -- queries -----------------------------------------------------------
    def query_did(self, mode_and_pid: str, header: str = DEFAULT_PCM_HEADER) -> ParsedResponse:
        self.set_header(header)
        raw = self.send_obd(format_request(mode_and_pid))
        return parse_response(raw, mode_and_pid)
