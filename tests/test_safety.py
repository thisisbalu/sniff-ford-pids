import pytest

from sniff_ford_pids import safety


@pytest.mark.parametrize("request_str", ["22 11 C6", "2211C6", "09 02", "0100", "3E 00"])
def test_read_services_allowed(request_str):
    safety.assert_allowed(request_str)  # must not raise


@pytest.mark.parametrize(
    "request_str",
    ["2E 11 C6 00", "2F 11 C6 03", "31 01 12 34", "14 FF FF FF", "04", "27 01", "11 01"],
)
def test_write_and_action_services_blocked(request_str):
    with pytest.raises(safety.SafetyError):
        safety.assert_allowed(request_str)


def test_session_blocked_without_opt_in():
    with pytest.raises(safety.SafetyError):
        safety.assert_allowed("10 03")


def test_extended_session_allowed_when_opted_in():
    safety.assert_allowed("10 03", extended_session=True)
    safety.assert_allowed("10 01", extended_session=True)  # returning to default is fine


def test_programming_session_blocked_even_when_opted_in():
    with pytest.raises(safety.SafetyError):
        safety.assert_allowed("10 02", extended_session=True)  # programming session


def test_malformed_request_rejected():
    with pytest.raises(safety.SafetyError):
        safety.assert_allowed("2")
