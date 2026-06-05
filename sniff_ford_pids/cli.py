"""Command-line entry point for sniff-ford-pids."""

from __future__ import annotations

import argparse
import sys

from . import __version__, defs, report, vehicle
from .elm import Availability, ElmDriver
from .scanner import Scanner, present_results
from .transport import SerialTransport, TransportError, list_serial_ports


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="sniff-ford-pids",
        description="Read-only enumeration of available Ford PCM Mode-22 PIDs via an "
        "OBDLink/ELM327 adapter. Never writes to the vehicle.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")

    conn = parser.add_argument_group("connection")
    conn.add_argument("-p", "--port", help="serial port (e.g. /dev/tty.usbserial-XXXX)")
    conn.add_argument("--baud", type=int, default=115200, help="serial baud rate (default 115200)")
    conn.add_argument("--timeout", type=float, default=5.0, help="per-request timeout seconds")
    conn.add_argument("--list-ports", action="store_true", help="list serial ports and exit")

    veh = parser.add_argument_group("vehicle (improves name confidence)")
    veh.add_argument("--model", help="vehicle model, e.g. 'F-150'")
    veh.add_argument("--engine", help="engine, e.g. '3.5L EcoBoost'")
    veh.add_argument("--year", type=int, help="model year")
    veh.add_argument("--no-vin", action="store_true", help="skip the VIN read (Mode 09)")

    scan = parser.add_argument_group("scan")
    scan.add_argument("--db", default=defs.DEFAULT_DB_PATH, help="path to a PID definition CSV")
    scan.add_argument(
        "--extended-session",
        action="store_true",
        help="enter UDS extended session (10 03) to reach extended-only PIDs; changes "
        "module mode briefly (still read-only). Off by default.",
    )
    scan.add_argument("--delay", type=float, default=0.0, help="delay between requests (seconds)")
    scan.add_argument("--all", action="store_true", help="show absent/skipped PIDs too")

    out = parser.add_argument_group("output")
    out.add_argument("-f", "--format", choices=("table", "csv", "json"), default="table")
    out.add_argument("-o", "--output", help="write to a file instead of stdout")
    out.add_argument("-q", "--quiet", action="store_true", help="suppress progress output")

    return parser


def _identify_vehicle(elm: ElmDriver, args: argparse.Namespace) -> vehicle.VehicleProfile:
    vin = None
    if not args.no_vin:
        try:
            vin = vehicle.parse_vin(elm.send_obd("09 02"))
        except Exception as exc:  # noqa: BLE001 - VIN read is best-effort
            print(f"warning: VIN read failed ({exc}); continuing", file=sys.stderr)
    return vehicle.build_profile(vin, model=args.model, engine=args.engine, year=args.year)


def _progress(index: int, total: int, result) -> None:
    if result.availability is Availability.PRESENT:
        d = result.pid_def
        print(f"[{index}/{total}] FOUND {d.mode_and_pid}  {d.short_name}", file=sys.stderr)
    else:
        print(f"[{index}/{total}] ...", end="\r", file=sys.stderr)


def main(argv: "list[str] | None" = None) -> int:
    args = build_parser().parse_args(argv)

    if args.list_ports:
        ports = list_serial_ports()
        print("\n".join(ports) if ports else "(no serial ports found)")
        return 0

    try:
        definitions = defs.load_defs(args.db)
    except OSError as exc:
        print(f"error: could not read PID database {args.db!r}: {exc}", file=sys.stderr)
        return 2

    if not args.port:
        print("error: --port is required (use --list-ports to discover one)", file=sys.stderr)
        return 2

    try:
        transport = SerialTransport(args.port, baudrate=args.baud, timeout=1.0)
    except TransportError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    elm = ElmDriver(transport, extended_session=args.extended_session, timeout=args.timeout)
    try:
        elm.initialize()
        profile = _identify_vehicle(elm, args)
        if not args.quiet:
            print(f"vehicle: {profile.describe()}", file=sys.stderr)

        filtered = defs.filter_by_vehicle(
            definitions, model=profile.model, engine=profile.engine, year=profile.year
        )
        scanner = Scanner(
            elm, extended_session=args.extended_session, request_delay=args.delay
        )
        results = scanner.scan(filtered, progress=None if args.quiet else _progress)
    finally:
        transport.close()

    shown = results if args.all else present_results(results)
    rendered = report.FORMATTERS[args.format](shown)

    if args.output:
        with open(args.output, "w", encoding="utf-8") as handle:
            handle.write(rendered + "\n")
        if not args.quiet:
            print(f"\nwrote {len(shown)} PIDs to {args.output}", file=sys.stderr)
    else:
        print("\n" + rendered)

    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
