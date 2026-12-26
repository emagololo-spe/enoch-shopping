"""ClamAV INSTREAM client. No file paths or user-controlled scanner commands."""
import hashlib
import re
import socket
import struct


class MalwareScanError(Exception):
    """A scan could not be completed safely."""


class ClamAVScanner:
    def __init__(self, *, host, port=3310, timeout=90, max_bytes=20 * 1024 * 1024):
        if not host or len(host) > 253 or not re.fullmatch(r"[A-Za-z0-9.-]+", host):
            raise MalwareScanError("A valid ClamAV host is required.")
        if not 1 <= int(port) <= 65535:
            raise MalwareScanError("Invalid ClamAV port.")
        if not 1 <= int(timeout) <= 600 or int(max_bytes) < 1:
            raise MalwareScanError("Invalid scanner limits.")
        self.host = host
        self.port = int(port)
        self.timeout = int(timeout)
        self.max_bytes = int(max_bytes)

    def ping(self):
        try:
            with socket.create_connection((self.host, self.port), timeout=self.timeout) as conn:
                conn.settimeout(self.timeout)
                conn.sendall(b"PING\\0")
                response = conn.recv(64).split(b"\\0", 1)[0]
        except (OSError, TimeoutError) as exc:
            raise MalwareScanError("The malware scanner health check failed.") from exc
        if response != b"PONG":
            raise MalwareScanError("The malware scanner did not return a valid health response.")
        return True

    def scan_stream(self, stream):
        digest = hashlib.sha256()
        total = 0
        try:
            with socket.create_connection((self.host, self.port), timeout=self.timeout) as conn:
                conn.settimeout(self.timeout)
                conn.sendall(b"INSTREAM\0")
                while True:
                    chunk = stream.read(64 * 1024)
                    if not chunk:
                        break
                    total += len(chunk)
                    if total > self.max_bytes:
                        raise MalwareScanError("File exceeds the configured malware-scan size limit.")
                    digest.update(chunk)
                    conn.sendall(struct.pack("!I", len(chunk)))
                    conn.sendall(chunk)
                conn.sendall(struct.pack("!I", 0))
                response = bytearray()
                while len(response) < 1024:
                    part = conn.recv(256)
                    if not part:
                        break
                    response.extend(part)
                    if b"\0" in part:
                        break
        except MalwareScanError:
            raise
        except (OSError, TimeoutError) as exc:
            raise MalwareScanError("The malware scanner could not complete the scan.") from exc

        message = bytes(response).split(b"\0", 1)[0].decode("utf-8", "replace")
        if message.endswith(": OK"):
            outcome = "clean"
        elif message.endswith(" FOUND"):
            outcome = "infected"
        else:
            raise MalwareScanError("The malware scanner returned an invalid or error response.")
        return {"outcome": outcome, "sha256": digest.hexdigest(), "size": total}
