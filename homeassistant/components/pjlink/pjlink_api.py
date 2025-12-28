from __future__ import annotations

import asyncio
import hashlib
from dataclasses import dataclass
from enum import IntEnum
from typing import Optional


# -----------------------------
# Exceptions
# -----------------------------

class PJLinkException(Exception):
    """Base exception for PJLink failures."""
    pass


class PJLinkTransportError(PJLinkException):
    def __init__(self, message: str, host: str, port: int, phase: str, inner: Exception | None = None):
        super().__init__(f"{message} (host={host}, port={port}, phase={phase})")
        self.host = host
        self.port = port
        self.phase = phase
        self.inner = inner


class PJLinkGreetingError(PJLinkException):
    def __init__(self, greeting: str):
        super().__init__(f"Invalid PJLink greeting: {greeting!r}")
        self.greeting = greeting


class PJLinkAuthRequiredError(PJLinkException):
    def __init__(self, greeting: str):
        super().__init__(f"Device requires authentication but no password was provided. Greeting: {greeting!r}")
        self.greeting = greeting


class PJLinkAuthError(PJLinkException):
    def __init__(self, command: str, response: str):
        super().__init__(f"PJLink authentication failed. command={command!r}, response={response!r}")
        self.command = command
        self.response = response


class PJLinkDeviceError(PJLinkException):
    def __init__(self, command: str, error_code: str, response: str):
        super().__init__(f"PJLink device error. command={command!r}, code={error_code!r}, response={response!r}")
        self.command = command
        self.error_code = error_code
        self.response = response
    @property
    def is_transient(self) -> bool:
        return self.error_code == "ERR3"


class PJLinkProtocolError(PJLinkException):
    def __init__(self, message: str, command: str | None = None, response: str | None = None):
        text = message
        if command is not None:
            text += f" command={command!r}"
        if response is not None:
            text += f" response={response!r}"
        super().__init__(text)
        self.command = command
        self.response = response


# -----------------------------
# Models
# -----------------------------

class PowerStatus(IntEnum):
    Unknown = -1
    StandBy = 0
    PoweredOn = 1
    Cooling = 2
    WarmUp = 3


@dataclass(frozen=True)
class ErrorStatusInfo:
    fan: int
    lamp: int
    temperature: int
    cover_open: int
    filter: int
    other: int


@dataclass(frozen=True)
class LampInfo:
    hours: int
    is_on: bool


# -----------------------------
# API
# -----------------------------

class PJLinkApi:
    """
    Strict PJLink Class 1 API.

    - Uses CR-terminated reads.
    - Validates greeting format.
    - Validates response format and command echo.
    - Raises exceptions for any ERRx/ERRA/etc.
    """

    COMMAND_PREFIX = "%1"

    def __init__(self, host: str, password: str, port: int = 4352, timeout: float = 5.0) -> None:
        if not host:
            raise ValueError("host must not be empty")

        self._host = host
        self._port = port
        self._password = password or ""
        self._timeout = timeout

        self._auth_hash: Optional[str] = None
        self._requires_auth: bool = False

    async def authenticate(self) -> bool:
        """
        Performs a real command to validate auth. Raises on protocol/transport errors.
        Returns True if auth is OK (or auth not required).
        Raises PJLinkAuthError if authentication fails.
        """
        await self.power_status()
        return True

    # ---- Power ----

    async def power_on(self) -> PowerStatus:
        resp = await self._execute("POWR", "1")
        return self._parse_power(resp)

    async def power_off(self) -> PowerStatus:
        resp = await self._execute("POWR", "0")
        return self._parse_power(resp)

    async def power_status(self) -> PowerStatus:
        resp = await self._execute("POWR", "?")
        return self._parse_power(resp)

    # ---- Input ----

    async def input_get(self) -> int:
        resp = await self._execute("INPT", "?")
        return int(resp)

    async def input_set(self, source: int) -> int:
        await self._execute("INPT", str(source))
        return await self.input_get()

    # ---- Mute ----

    async def mute_get(self) -> int:
        resp = await self._execute("AVMT", "?")
        return int(resp)

    async def mute_set(self, state: int) -> int:
        await self._execute("AVMT", str(state))
        return await self.mute_get()

    # ---- Status ----

    async def errors_get(self) -> ErrorStatusInfo:
        v = await self._execute("ERST", "?")
        if len(v) != 6:
            raise PJLinkProtocolError("ERST payload must be 6 characters", command="ERST", response=v)
        return ErrorStatusInfo(*(int(c) for c in v))

    async def lamp_get(self) -> LampInfo:
        v = await self._execute("LAMP", "?")
        parts = v.split()
        if len(parts) != 2:
            raise PJLinkProtocolError("LAMP payload must be 'hours state'", command="LAMP", response=v)
        return LampInfo(hours=int(parts[0]), is_on=(parts[1] == "1"))

    # ---- Info ----

    async def name_get(self) -> str:
        return await self._execute("NAME", "?")

    async def manufacturer_get(self) -> str:
        return await self._execute("INF1", "?")

    async def product_get(self) -> str:
        return await self._execute("INF2", "?")

    async def other_info_get(self) -> str:
        return await self._execute("INFO", "?")

    async def inputs_list(self) -> str:
        # Strict: do not swallow unsupported.
        return await self._execute("INST", "?")

    # -----------------------------
    # Internals
    # -----------------------------

    async def _execute(self, command: str, param: str) -> str:
        """
        Performs one PJLink command over a fresh TCP connection.
        Returns the value to the right of '=' if OK.
        Raises:
          - PJLinkDeviceError for ERR1..ERR4
          - PJLinkAuthError for ERRA
          - PJLinkProtocolError for malformed/incorrect responses
          - PJLinkTransportError for socket/timeouts
        """
        cmd = command.strip().upper()
        line = f"{self.COMMAND_PREFIX}{cmd} {param}\r"

        reader, writer = await self._connect_and_handshake()

        try:
            full = (self._auth_hash + line) if self._requires_auth else line
            await self._send(writer, full)
            raw_resp = await self._read_cr_line(reader, phase=f"read_response:{cmd}")

            resp_cmd, value = self._parse_response(raw_resp, expected_cmd=cmd)
            if resp_cmd != cmd:
                raise PJLinkProtocolError("Response command mismatch", command=cmd, response=raw_resp)

            return value

        finally:
            writer.close()
            try:
                await writer.wait_closed()
            except Exception:
                pass

    async def _connect_and_handshake(self):
        try:
            conn = asyncio.open_connection(self._host, self._port)
            reader, writer = await asyncio.wait_for(conn, timeout=self._timeout)
        except Exception as ex:
            raise PJLinkTransportError("Failed to connect", self._host, self._port, phase="connect", inner=ex) from ex

        greeting = await self._read_cr_line(reader, phase="read_greeting")

        # Greeting is "PJLINK 0" or "PJLINK 1 <salt>"
        parts = greeting.strip().split()
        if len(parts) < 2 or parts[0] != "PJLINK":
            writer.close()
            await writer.wait_closed()
            raise PJLinkGreetingError(greeting)

        mode = parts[1]
        if mode == "0":
            self._requires_auth = False
            self._auth_hash = None
            return reader, writer

        if mode != "1":
            writer.close()
            await writer.wait_closed()
            raise PJLinkGreetingError(greeting)

        if len(parts) < 3:
            writer.close()
            await writer.wait_closed()
            raise PJLinkGreetingError(greeting)

        if not self._password:
            writer.close()
            await writer.wait_closed()
            raise PJLinkAuthRequiredError(greeting)

        salt = parts[2]
        self._auth_hash = hashlib.md5((salt + self._password).encode("ascii")).hexdigest()
        self._requires_auth = True
        return reader, writer

    async def _send(self, writer, command_with_cr: str) -> None:
        try:
            writer.write(command_with_cr.encode("ascii"))
            await asyncio.wait_for(writer.drain(), timeout=self._timeout)
        except Exception as ex:
            raise PJLinkTransportError("Failed sending command", self._host, self._port, phase="send", inner=ex) from ex

    async def _read_cr_line(self, reader, phase: str) -> str:
        try:
            buf = bytearray()
            while True:
                b = await asyncio.wait_for(reader.readexactly(1), timeout=self._timeout)
                if b == b"\r":
                    break
                if b != b"\n":
                    buf.extend(b)
            return buf.decode("ascii", errors="replace")
        except Exception as ex:
            raise PJLinkTransportError("Failed reading from device", self._host, self._port, phase=phase, inner=ex) from ex

    @staticmethod
    def _parse_response(raw: str, expected_cmd: str) -> tuple[str, str]:
        """
        Parses '%1XXXX=VALUE' responses.
        """
        text = raw.strip()

        # Some devices may return "PJLINK ERRA" (rare); treat as auth error.
        if text.startswith("PJLINK") and "ERRA" in text:
            raise PJLinkAuthError(expected_cmd, raw)

        if "=" not in text or not text.startswith("%1"):
            raise PJLinkProtocolError("Malformed response", command=expected_cmd, response=raw)

        left, right = text.split("=", 1)
        left = left.strip()
        value = right.strip()

        if len(left) < 3:
            raise PJLinkProtocolError("Malformed response command section", command=expected_cmd, response=raw)

        resp_cmd = left[2:].upper()

        upper = value.upper()
        if upper == "ERRA":
            raise PJLinkAuthError(expected_cmd, raw)
        if upper in ("ERR1", "ERR2", "ERR3", "ERR4"):
            raise PJLinkDeviceError(expected_cmd, upper, raw)

        return resp_cmd, value

    @staticmethod
    def _parse_power(value: str) -> PowerStatus:
        try:
            i = int(value)
        except Exception:
            return PowerStatus.Unknown
        return PowerStatus(i) if i in (0, 1, 2, 3) else PowerStatus.Unknown
