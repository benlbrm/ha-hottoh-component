"""A fake HottoH wifi module (single TCP client, HottoH framing)."""

from __future__ import annotations

import socket
import threading
import time

# Stove type 0b1001: room 1 sensor enabled, 2 fans (bits 12-13 = "10").
STOVE_TYPE = 9


class FakeStove:
    """Answer INF / DAT 0 / DAT 2 reads and record DAT writes."""

    def __init__(self) -> None:
        self.server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.server.bind(("127.0.0.1", 0))
        self.server.listen(1)
        self.port = self.server.getsockname()[1]
        self.set_temp = 200  # tenths of degree
        self.room_temp = 215
        self.eco = "0"
        self.state = 8  # power
        self.fan1 = 3
        self.fan1_speed = 3  # reported speed level
        # Delay before a write is applied, writes ignored (stove refusing).
        self.apply_delay = 0.0
        self.ignore_writes = False
        self._scheduled: list[tuple[float, str, str]] = []
        self.writes: list[list[str]] = []
        self.connections = 0
        self.active = 0
        self.closed = threading.Event()
        self._stopping = False
        self._conn: socket.socket | None = None
        self._thread = threading.Thread(target=self._serve, daemon=True)
        self._thread.start()

    def _serve(self) -> None:
        while True:
            try:
                conn, _ = self.server.accept()
            except OSError:
                return
            if self._stopping:
                conn.close()
                return
            self._conn = conn
            self.connections += 1
            self.active += 1
            self.closed.clear()
            self._handle(conn)
            self.active -= 1
            self.closed.set()

    def _handle(self, conn: socket.socket) -> None:
        buffer = b""
        with conn:
            while True:
                try:
                    chunk = conn.recv(1024)
                except OSError:
                    return
                if not chunk:
                    return
                buffer += chunk
                while b"\n" in buffer:
                    line, buffer = buffer.split(b"\n", 1)
                    try:
                        conn.sendall(self._answer(line.decode()))
                    except OSError:
                        return

    def _dat0(self) -> list[str]:
        fields = ["0"] * 36
        fields[0] = "#00000C---0000DATR0"
        fields[1] = "9"  # manufacturer CMG
        fields[4] = str(STOVE_TYPE)
        fields[5] = str(self.state)
        fields[6] = "1"  # on
        fields[7] = self.eco
        fields[9] = str(self.room_temp)
        fields[10] = str(self.set_temp)
        fields[21] = "1234"  # smoke 123.4 °C
        fields[22] = "3"
        fields[26] = "1500"
        fields[27] = str(self.fan1_speed)
        fields[28] = str(self.fan1)
        fields[29] = "5"
        fields[31] = "2"
        return fields

    def _apply_due_writes(self) -> None:
        now = time.monotonic()
        for item in [item for item in self._scheduled if item[0] <= now]:
            self._scheduled.remove(item)
            _, register, value = item
            if register == "3":
                self.set_temp = int(value)
            elif register == "1":
                self.eco = value
            elif register == "5":
                self.fan1 = int(value)

    def _answer(self, request: str) -> bytes:
        self._apply_due_writes()
        body = request[10:-4]  # strip "#00000C---" and CRC
        command, params = body[4:8], body[8:].split(";")
        if command == "INFR":
            fields = ["#00000C---0000INFR", "1.2.3", "80"]
        elif command == "DATW":
            self.writes.append(params[:2])
            if not self.ignore_writes:
                self._scheduled.append(
                    (time.monotonic() + self.apply_delay, params[0], params[1])
                )
            fields = ["#00000C---0000DATW", "OK"]
        elif params[0] == "2":
            fields = ["#00000C---0000DATR2", "0", "0", "40", "0", "0"]
        else:
            fields = self._dat0()
        return (";".join(fields) + ";ABCD\n").encode()

    def close(self) -> None:
        """Stop serving and end the server thread."""
        if self._stopping:
            return
        self._stopping = True
        if (conn := self._conn) is not None:
            try:
                conn.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
        # Wake up accept() so the thread can end.
        try:
            socket.create_connection(("127.0.0.1", self.port), timeout=1).close()
        except OSError:
            pass
        self._thread.join(2)
        self.server.close()
