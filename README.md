# sniff-ford-pids

Read-only tool that enumerates the **available Mode-22 PIDs on a Ford PCM** using
an OBDLink (or other ELM327/STN) adapter, and labels each with a human name (e.g.
`2211C6` → `EOP_PRESS`) from a community-sourced definition database.

It **never writes to the vehicle.** Every frame passes through a deny-by-default
safety guard (`safety.py`) that permits only non-destructive read services
(`0x22` ReadDataByIdentifier, `0x09` VIN, `0x01`, and `0x3E` keepalive). Writes,
actuator/IO control, routines, and DTC clears are blocked before they reach the
wire. There is no value/units output by design — just the PID and its name.

## How it works

1. Connect to the adapter, init for ISO 15765-4 CAN @ 500 kbps, address the PCM
   (`7E0` request / `7E8` response).
2. Identify the vehicle via a read-only VIN request (Mode 09 PID 02), or
   `--model/--engine/--year`. This filters the name DB to the connected car.
3. For each known DID in the DB, send `22 XX XX` and classify the reply:
   `62…` = present, `7F 22 31/11/12` = absent, `7F 22 78` = retry.
4. Print the present PIDs with name, description, and the source/confidence of
   the name.

### Names are *likely*, not guaranteed

Ford reuses DIDs differently across model/year/engine — even between identical
trucks from different assembly plants. So:

- The **car** is the only ground truth for *which* PIDs respond.
- A **name** from the DB is a best-effort label. Results show whether the name
  came from a list for *your* platform (`match`) or another (`cross-model`).

## Install

```bash
pip install -e .          # runtime (pyserial)
pip install -e '.[dev]'   # + pytest
```

## Usage

```bash
# discover the serial port
sniff-ford-pids --list-ports

# scan the PCM, naming filtered to your vehicle
sniff-ford-pids --port /dev/tty.usbserial-XXXX --model "F-150" --engine "3.5L EcoBoost"

# include extended-only PIDs (enters UDS extended session; still read-only)
sniff-ford-pids --port /dev/tty.usbserial-XXXX --extended-session

# machine-readable output
sniff-ford-pids --port /dev/tty.usbserial-XXXX --format json -o pids.json
```

## The PID database

`src/sniff_ford_pids/data/ford_pcm_pids.csv` is a **best-effort seed** compiled
from public community lists (FORScan/Torque threads, see `source_url` per row).
Coverage is partial and skewed toward popular platforms.

The loader accepts the **Torque Pro CSV format** directly, so you can extend the
DB by dropping in community lists. Columns:

```
mode_and_pid, short_name, long_name, units, equation, header, source_model, source_url, extended_only
```

(`units`/`equation` are stored for provenance but never evaluated — this tool
does not read values.)

## Testing

```bash
pytest
```

All tests run without hardware, using recorded ELM responses as fixtures.
