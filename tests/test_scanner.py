from sniff_ford_pids import report
from sniff_ford_pids.defs import FilteredDefs, PidDef
from sniff_ford_pids.elm import Availability, ParsedResponse
from sniff_ford_pids.scanner import Scanner, present_results


class FakeElm:
    """Stand-in ELM driver returning canned availability per DID."""

    def __init__(self, present_dids, *, extended_session=False):
        self._present = set(present_dids)
        self.extended_entered = False
        self.keepalives = 0
        self.queried = []

    def enter_extended_session(self):
        self.extended_entered = True
        return ParsedResponse(Availability.PRESENT)

    def tester_present(self):
        self.keepalives += 1

    def query_did(self, mode_and_pid, header="7E0"):
        self.queried.append((mode_and_pid, header))
        if mode_and_pid in self._present:
            return ParsedResponse(Availability.PRESENT, b"\x00\x01")
        return ParsedResponse(Availability.ABSENT, detail="NRC 0x31")


def _filtered():
    return FilteredDefs(
        matching=[PidDef("221E1C", "TFT", header="7E0", source_model="F-150")],
        other=[
            PidDef("221310", "EOT", source_model="6.0L"),
            PidDef("22ABCD", "EXT", extended_only=True, source_model="6.0L"),
        ],
    )


def test_scan_classifies_and_orders_matching_first():
    elm = FakeElm(present_dids={"221E1C"})
    results = Scanner(elm).scan(_filtered())

    assert [r.pid_def.short_name for r in results] == ["TFT", "EOT", "EXT"]
    assert results[0].availability is Availability.PRESENT
    assert results[0].confidence == "match"
    assert results[1].availability is Availability.ABSENT
    # extended-only PID is skipped when not in extended session
    assert results[2].availability is Availability.SKIPPED


def test_present_results_filter():
    elm = FakeElm(present_dids={"221E1C", "221310"})
    results = Scanner(elm).scan(_filtered())
    present = present_results(results)
    assert {r.pid_def.short_name for r in present} == {"TFT", "EOT"}


def test_extended_session_enters_and_probes_extended_only():
    elm = FakeElm(present_dids={"22ABCD"}, extended_session=True)
    results = Scanner(elm, extended_session=True).scan(_filtered())
    assert elm.extended_entered is True
    ext = [r for r in results if r.pid_def.short_name == "EXT"][0]
    assert ext.availability is Availability.PRESENT


def test_report_formats_render():
    elm = FakeElm(present_dids={"221E1C"})
    present = present_results(Scanner(elm).scan(_filtered()))
    assert "221E1C" in report.to_table(present)
    assert "221E1C" in report.to_csv(present)
    assert "221E1C" in report.to_json(present)
