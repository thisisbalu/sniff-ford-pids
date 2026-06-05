from sniff_ford_pids import vehicle


def _vin_response(vin: str) -> str:
    # Mode 09 PID 02 multiframe, reassembled: 49 02 01 <17 ascii bytes>
    ascii_hex = "".join(f"{ord(c):02X}" for c in vin)
    return f"7E8 49 02 01 {ascii_hex}\r>"


def test_parse_vin():
    vin = "1FTFW1ET5DFC12345"
    assert vehicle.parse_vin(_vin_response(vin)) == vin


def test_parse_vin_missing():
    assert vehicle.parse_vin("NO DATA\r>") is None


def test_year_from_vin():
    assert vehicle.year_from_vin("1FTFW1ET5DFC12345") == 2013  # 10th char 'D'
    assert vehicle.year_from_vin("1FTFW1ET5MFC12345") == 2021  # 'M'
    assert vehicle.year_from_vin(None) is None


def test_build_profile_prefers_explicit_year():
    profile = vehicle.build_profile("1FTFW1ET5DFC12345", model="F-150", year=2020)
    assert profile.year == 2020  # explicit overrides VIN-derived 2013
    assert profile.model == "F-150"


def test_build_profile_derives_year_from_vin():
    profile = vehicle.build_profile("1FTFW1ET5DFC12345")
    assert profile.year == 2013
