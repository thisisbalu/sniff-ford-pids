import textwrap

from sniff_ford_pids import defs


def test_load_bundled_db_has_entries():
    loaded = defs.load_defs()
    assert loaded, "bundled DB should not be empty"
    by_pid = {d.mode_and_pid: d for d in loaded}
    assert "221E1C" in by_pid
    assert by_pid["221E1C"].short_name == "TFT"


def test_load_torque_format(tmp_path):
    csv_text = textwrap.dedent(
        """\
        Name,ShortName,ModeAndPID,Equation,Min Value,Max Value,Units,OBD Header
        Engine Oil Pressure,EOP_PRESS,2211C6,A*0.05,0,1000,kPa,7E0
        """
    )
    path = tmp_path / "torque.csv"
    path.write_text(csv_text)
    loaded = defs.load_defs(str(path))
    assert len(loaded) == 1
    d = loaded[0]
    assert d.mode_and_pid == "2211C6"
    assert d.short_name == "EOP_PRESS"
    assert d.long_name == "Engine Oil Pressure"
    assert d.units == "kPa"
    assert d.header == "7E0"
    assert d.service == "22" and d.did == "11C6"


def test_filter_by_vehicle_partitions_and_orders():
    sample = [
        defs.PidDef("221E1C", "TFT", source_model="F-150 3.5L EcoBoost"),
        defs.PidDef("221310", "EOT", source_model="Ford 6.0L PowerStroke"),
    ]
    filtered = defs.filter_by_vehicle(sample, model="F-150", engine="EcoBoost")
    assert [d.short_name for d in filtered.matching] == ["TFT"]
    assert [d.short_name for d in filtered.other] == ["EOT"]

    ordered = filtered.in_scan_order()
    assert ordered[0][1] == "match"
    assert ordered[-1][1] == "cross-model"


def test_filter_without_hints_is_all_cross_model():
    sample = [defs.PidDef("221E1C", "TFT", source_model="F-150")]
    filtered = defs.filter_by_vehicle(sample)
    assert filtered.matching == []
    assert len(filtered.other) == 1
