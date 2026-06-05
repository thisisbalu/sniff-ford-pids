"""Serial transport for talking to an ELM327/STN adapter (e.g. OBDLink SX/MX+).

``Transport`` is a small interface so the ELM driver can be exercised against a
fake in tests with no hardware attached. ``SerialTransport`` is the real one and
lazily imports pyserial so the rest of the package imports cleanly without it.
"""

from __future__ import annotations

import time
from abc import ABC, abstractmethod


class TransportError(Exception):
    """Raised for connection / IO problems with the adapter."""


class Transport(ABC):
    """Minimal byte stream with ELM's ``>`` prompt framing."""

    @abstractmethod
    def write(self, data: bytes) -> None:  # pragma: no cover - interface
        ...

    @abstractmethod
    def read_until_prompt(self, timeout: float = 5.0) -> str:  # pragma: no cover - interface
        ...

    def close(self) -> None:  # pragma: no cover - interface
        ...


class SerialTransport(Transport):
    """pyserial-backed transport. Reads until the ELM ``>`` prompt is seen."""

    PROMPT = b">"

    def __init__(self, port: str, baudrate: int = 115200, timeout: float = 1.0) -> None:
        try:
            import serial  # type: ignore
        except ImportError as exc:  # pragma: no cover - environment dependent
            raise TransportError(
                "pyserial is required for a real connection: pip install pyserial"
            ) from exc
        try:
            self._serial = serial.Serial(port, baudrate=baudrate, timeout=timeout)
        except Exception as exc:  # serial.SerialException and friends
            raise TransportError(f"could not open serial port {port!r}: {exc}") from exc

    def write(self, data: bytes) -> None:
        self._serial.write(data)
        self._serial.flush()

    def read_until_prompt(self, timeout: float = 5.0) -> str:
        deadline = time.monotonic() + timeout
        buf = bytearray()
        while time.monotonic() < deadline:
            chunk = self._serial.read(1)
            if not chunk:
                continue
            buf += chunk
            if chunk == self.PROMPT:
                break
        return buf.decode("ascii", errors="replace")

    def close(self) -> None:
        try:
            self._serial.close()
        except Exception:  # pragma: no cover - best effort
            pass


def list_serial_ports() -> "list[str]":
    """Return candidate serial port device paths, or [] if pyserial is absent."""
    try:
        from serial.tools import list_ports  # type: ignore
    except ImportError:  # pragma: no cover - environment dependent
        return []
    return [p.device for p in list_ports.comports()]
