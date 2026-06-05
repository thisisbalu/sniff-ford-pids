"""Read-only safety guard.

A deny-by-default whitelist of OBD/UDS service IDs. Only non-destructive *read*
services may ever be transmitted. Any attempt to send a write/action service
raises :class:`SafetyError` before the bytes reach the serial port. This is the
technical enforcement of the project's "never change a value / don't interfere"
requirement.

Every frame the program sends MUST pass through :func:`assert_allowed`.
"""

from __future__ import annotations

__all__ = ["SafetyError", "assert_allowed", "allowed_services", "parse_service_id"]


class SafetyError(Exception):
    """Raised when a request would transmit a non-whitelisted service."""


# Non-destructive read services that may be sent. Deny-by-default: anything not
# in here is blocked.
_BASE_ALLOWED = frozenset(
    {
        0x01,  # OBD-II: request current powertrain data (read)
        0x09,  # OBD-II: request vehicle information / VIN (read)
        0x22,  # UDS ReadDataByIdentifier: the core enhanced-PID read
        0x3E,  # UDS TesterPresent: a no-op session keepalive
    }
)

# DiagnosticSessionControl is handled specially (see assert_allowed): it does not
# write data but it does change the module's mode, so it is gated behind
# --extended-session and restricted to default/extended sessions only.
_ALLOWED_SESSION_SUBFUNCTIONS = frozenset({0x01, 0x03})  # default, extended (never programming)

# Listed only to produce clear error messages. Presence here is informational;
# the actual policy is the allowlist above.
_KNOWN_WRITE_SERVICES = {
    0x04: "ClearDiagnosticInformation (OBD)",
    0x11: "ECUReset",
    0x14: "ClearDiagnosticInformation",
    0x27: "SecurityAccess",
    0x28: "CommunicationControl",
    0x2C: "DynamicallyDefineDataIdentifier",
    0x2E: "WriteDataByIdentifier",
    0x2F: "InputOutputControlByIdentifier",
    0x31: "RoutineControl",
    0x34: "RequestDownload",
    0x35: "RequestUpload",
    0x36: "TransferData",
    0x37: "RequestTransferExit",
}


def allowed_services(extended_session: bool = False) -> "frozenset[int]":
    """Return the set of permitted service IDs (excluding the specially-handled 0x10)."""
    return _BASE_ALLOWED


def _hex_bytes(request: str) -> "list[int]":
    compact = request.replace(" ", "").strip()
    if len(compact) < 2 or len(compact) % 2 != 0:
        raise SafetyError(f"cannot parse hex bytes from request {request!r}")
    try:
        return [int(compact[i : i + 2], 16) for i in range(0, len(compact), 2)]
    except ValueError as exc:
        raise SafetyError(f"invalid hex in request {request!r}") from exc


def parse_service_id(request: str) -> int:
    """Return the first (service) byte of a hex request string like ``22 11 C6``."""
    return _hex_bytes(request)[0]


def assert_allowed(request: str, *, extended_session: bool = False) -> None:
    """Raise :class:`SafetyError` unless ``request`` is a permitted read service.

    ``request`` is a hex string such as ``"22 11 C6"`` or ``"2211C6"``.
    """
    payload = _hex_bytes(request)
    sid = payload[0]

    if sid == 0x10:  # DiagnosticSessionControl
        if not extended_session:
            raise SafetyError(
                "DiagnosticSessionControl (0x10) is blocked unless --extended-session is set"
            )
        sub = payload[1] if len(payload) > 1 else None
        if sub not in _ALLOWED_SESSION_SUBFUNCTIONS:
            raise SafetyError(
                f"only default(0x01)/extended(0x03) sessions are permitted, got "
                f"{('0x%02X' % sub) if sub is not None else 'none'}"
            )
        return

    if sid in allowed_services(extended_session):
        return

    name = _KNOWN_WRITE_SERVICES.get(sid, "non-whitelisted service")
    raise SafetyError(
        f"blocked service 0x{sid:02X} ({name}) in request {request!r}: only read "
        f"services {sorted('0x%02X' % s for s in _BASE_ALLOWED)} are permitted"
    )
