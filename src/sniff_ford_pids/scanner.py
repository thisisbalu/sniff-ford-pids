"""Discovery orchestration: probe known DIDs and classify each as present/absent.

The scanner is the read-only heart of the tool. For each definition it issues a
single Mode-22 ``ReadDataByIdentifier`` and records whether the module answered.
It never sends anything but reads (enforced again in the ELM driver via the
safety guard).
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Callable, Iterable, Iterator, Optional

from .defs import FilteredDefs, PidDef
from .elm import Availability, DEFAULT_PCM_HEADER, ElmDriver


@dataclass
class ScanResult:
    pid_def: PidDef
    availability: Availability
    confidence: str  # "match" | "cross-model"
    detail: str = ""

    @property
    def is_present(self) -> bool:
        return self.availability is Availability.PRESENT


ProgressFn = Optional[Callable[[int, int, "ScanResult"], None]]


class Scanner:
    def __init__(
        self,
        elm: ElmDriver,
        *,
        extended_session: bool = False,
        request_delay: float = 0.0,
        keepalive_interval: float = 2.0,
    ) -> None:
        self._elm = elm
        self._extended = extended_session
        self._delay = request_delay
        self._keepalive_interval = keepalive_interval
        self._last_contact = 0.0

    def _keepalive(self) -> None:
        """Hold the extended session open with TesterPresent if it's been a while."""
        if not self._extended:
            return
        now = time.monotonic()
        if now - self._last_contact >= self._keepalive_interval:
            self._elm.tester_present()
        self._last_contact = time.monotonic()

    def scan(
        self,
        filtered: FilteredDefs,
        *,
        progress: ProgressFn = None,
    ) -> "list[ScanResult]":
        items = filtered.in_scan_order()
        total = len(items)

        if self._extended:
            self._elm.enter_extended_session()
            self._last_contact = time.monotonic()

        results: "list[ScanResult]" = []
        for index, (pid_def, confidence) in enumerate(items, start=1):
            result = self._probe(pid_def, confidence)
            results.append(result)
            if progress is not None:
                progress(index, total, result)
            if self._delay:
                time.sleep(self._delay)
        return results

    def _probe(self, pid_def: PidDef, confidence: str) -> ScanResult:
        if pid_def.extended_only and not self._extended:
            return ScanResult(
                pid_def,
                Availability.SKIPPED,
                confidence,
                "extended-only PID; re-run with --extended-session",
            )
        self._keepalive()
        header = pid_def.header or DEFAULT_PCM_HEADER
        parsed = self._elm.query_did(pid_def.mode_and_pid, header=header)
        return ScanResult(pid_def, parsed.availability, confidence, parsed.detail)


def present_results(results: Iterable[ScanResult]) -> "list[ScanResult]":
    return [r for r in results if r.is_present]
