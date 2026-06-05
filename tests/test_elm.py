from sniff_ford_pids import safety
from sniff_ford_pids.elm import Availability, ElmDriver, format_request, parse_response


def test_format_request():
    assert format_request("2211C6") == "22 11 C6"
    assert format_request("22 11 c6") == "22 11 C6"


def test_parse_positive_single_frame_with_header():
    # 7E8 (header) 06 (PCI len) 62 11 C6 (echo) 12 34 56 (data)
    raw = "7E8 06 62 11 C6 12 34 56\r\r>"
    parsed = parse_response(raw, "2211C6")
    assert parsed.availability is Availability.PRESENT
    assert parsed.data_bytes == bytes([0x12, 0x34, 0x56])


def test_parse_positive_no_header_no_spaces():
    parsed = parse_response("6211C6ABCD>", "2211C6")
    assert parsed.availability is Availability.PRESENT
    assert parsed.data_bytes == bytes([0xAB, 0xCD])


def test_parse_negative_request_out_of_range_is_absent():
    raw = "7E8 03 7F 22 31\r\r>"
    parsed = parse_response(raw, "2211C6")
    assert parsed.availability is Availability.ABSENT
    assert "31" in parsed.detail


def test_parse_response_pending():
    parsed = parse_response("7E8 03 7F 22 78\r>", "2211C6")
    assert parsed.availability is Availability.PENDING


def test_parse_no_data():
    parsed = parse_response("NO DATA\r\r>", "2211C6")
    assert parsed.availability is Availability.NO_DATA


def test_parse_error_token():
    parsed = parse_response("CAN ERROR\r>", "2211C6")
    assert parsed.availability is Availability.ERROR


def test_positive_payload_containing_7f22_is_still_present():
    # data bytes happen to include 7F 22 -- must not be misread as a negative
    parsed = parse_response("7E8 62 11 C6 7F 22 01", "2211C6")
    assert parsed.availability is Availability.PRESENT


class RecordingTransport:
    """Captures written commands and replays canned responses."""

    def __init__(self, responses):
        self.responses = list(responses)
        self.written = []

    def write(self, data):
        self.written.append(data.decode("ascii").strip())

    def read_until_prompt(self, timeout=5.0):
        return self.responses.pop(0) if self.responses else ">"

    def close(self):
        pass


def test_driver_initialize_sends_expected_setup():
    transport = RecordingTransport(["OK>"] * 6)
    ElmDriver(transport).initialize()
    assert transport.written == ["ATZ", "ATE0", "ATL0", "ATS0", "ATH1", "ATSP6"]


def test_query_did_sets_header_and_classifies():
    transport = RecordingTransport(["OK>", "7E8 62 11 C6 00 00>"])
    driver = ElmDriver(transport)
    result = driver.query_did("2211C6")
    assert "ATSH7E0" in transport.written
    assert "22 11 C6" in transport.written
    assert result.availability is Availability.PRESENT


def test_driver_blocks_write_request():
    transport = RecordingTransport([">"])
    driver = ElmDriver(transport)
    try:
        driver.send_obd("2E 11 C6 00")
        assert False, "expected SafetyError"
    except safety.SafetyError:
        pass
    assert transport.written == []  # nothing reached the wire
