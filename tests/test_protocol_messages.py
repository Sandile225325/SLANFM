import hashlib
import json
import struct
import tempfile
import unittest
from pathlib import Path

from protocol.protocol import (
    InvalidChunk,
    InvalidMessage,
    check_chunk_size,
    compute_hashes,
    error,
    ok,
    ready,
    recv_exact,
    recv_message,
    send_message,
)


class FakeSocket:
    def __init__(self, data=b"", step=None):
        self.data = bytearray(data)
        self.step = step
        self.sent = bytearray()

    def recv(self, n):
        n = min(n, self.step or n)
        chunk = bytes(self.data[:n])
        del self.data[:n]
        return chunk

    def sendall(self, data):
        self.sent += data


def frame(payload: bytes) -> bytes:
    return struct.pack(">I", len(payload)) + payload


class HelpersTests(unittest.TestCase):
    def test_reply_builders(self):
        self.assertEqual(ok(a=1), {"status": "success", "a": 1})
        self.assertEqual(error("bad", code=2), {"status": "error", "message": "bad", "code": 2})
        self.assertEqual(ready(size=5), {"status": "ready", "size": 5})


class RecvTests(unittest.TestCase):
    def test_recv_exact_reassembles_partial_reads(self):
        sock = FakeSocket(b"abcdefgh", step=3)
        self.assertEqual(recv_exact(sock, 8), b"abcdefgh")

    def test_recv_exact_raises_on_closed_connection(self):
        with self.assertRaises(ConnectionError):
            recv_exact(FakeSocket(b"ab"), 5)

    def test_message_roundtrip_unicode(self):
        sender = FakeSocket()
        message = {"command": "list", "name": "Отчёт.txt"}
        send_message(sender, message)
        self.assertEqual(recv_message(FakeSocket(sender.sent, step=2)), message)

    def test_invalid_json_rejected(self):
        for payload in (b"{", b"\xff\xfe", b"[]", b"1", b'"x"', b"null"):
            with self.subTest(payload=payload):
                with self.assertRaises(InvalidMessage):
                    recv_message(FakeSocket(frame(payload)))

    def test_deeply_nested_json_rejected(self):
        payload = b"[" * 100000 + b"]" * 100000
        with self.assertRaises(InvalidMessage):
            recv_message(FakeSocket(frame(payload)), max_size=len(payload))

    def test_message_at_limit_accepted(self):
        payload = json.dumps({"a": 1}).encode()
        self.assertEqual(recv_message(FakeSocket(frame(payload)), max_size=len(payload)), {"a": 1})


class ChunkSizeTests(unittest.TestCase):
    def test_valid(self):
        for args in ((1, 10, 10), (10, 10, 10), (5, 10, 5)):
            with self.subTest(args=args):
                check_chunk_size(*args)

    def test_invalid(self):
        for args in ((0, 10, 10), (11, 10, 100), (6, 10, 5)):
            with self.subTest(args=args):
                with self.assertRaises(InvalidChunk):
                    check_chunk_size(*args)


class HashTests(unittest.TestCase):
    def test_compute_hashes(self):
        data = b"x" * (64 * 1024 + 17)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "f.bin"
            path.write_bytes(data)
            md5, sha = compute_hashes(path)
        self.assertEqual(md5, hashlib.md5(data).hexdigest())
        self.assertEqual(sha, hashlib.sha256(data).hexdigest())

    def test_empty_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "empty"
            path.write_bytes(b"")
            md5, sha = compute_hashes(path)
        self.assertEqual(md5, hashlib.md5(b"").hexdigest())
        self.assertEqual(sha, hashlib.sha256(b"").hexdigest())
