import json
import struct
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from client.client import FileClient
from client.config import ClientConfig
from client.version import CLIENT_VERSION
from protocol.protocol import Command, Status
from server.auth import AuthSessionCounter
from server.config import ServerConfig
from server.session import ClientSession


class FakeSocket:
    def __init__(self, payload=None):
        self.data = bytearray()
        if payload is not None:
            data = json.dumps(payload).encode("utf-8")
            self.data += struct.pack(">I", len(data)) + data
        self.sent = bytearray()

    def recv(self, n):
        chunk = bytes(self.data[:n])
        del self.data[:n]
        return chunk

    def sendall(self, data):
        self.sent += data


def make_session(payload=None, allowed=()):
    config = ServerConfig()
    config.allowed_client_versions = list(allowed)
    sock = FakeSocket(payload)
    session = ClientSession(
        sock, ("127.0.0.1", 1234), None, config, None, None, None, AuthSessionCounter(config)
    )
    return session, sock


def sent_messages(sock):
    messages = []
    data = bytes(sock.sent)
    while data:
        length = struct.unpack(">I", data[:4])[0]
        messages.append(json.loads(data[4:4 + length].decode("utf-8")))
        data = data[4 + length:]
    return messages


class ServerVersionCheckTests(unittest.TestCase):
    def test_init_reports_version_check_state(self):
        session, _ = make_session()
        self.assertFalse(session._init_message(False)["version_check"])

        session, _ = make_session(allowed=["2.0.0"])
        self.assertTrue(session._init_message(False)["version_check"])

    def test_allowed_version_accepted(self):
        session, sock = make_session(
            {"command": Command.HELLO, "version": "2.0.0"}, allowed=["2.0.0"]
        )
        self.assertTrue(session._check_client_version())
        self.assertEqual(sent_messages(sock)[0]["status"], Status.SUCCESS)

    def test_outdated_version_rejected_with_allowed_list(self):
        session, sock = make_session(
            {"command": Command.HELLO, "version": "1.0.0"}, allowed=["2.0.0"]
        )
        self.assertFalse(session._check_client_version())

        response = sent_messages(sock)[0]
        self.assertEqual(response["status"], Status.ERROR)
        self.assertIn("1.0.0", response["message"])
        self.assertEqual(response["allowed_versions"], ["2.0.0"])

    def test_missing_hello_rejected(self):
        session, sock = make_session({"command": Command.LIST}, allowed=["2.0.0"])
        self.assertFalse(session._check_client_version())

        response = sent_messages(sock)[0]
        self.assertEqual(response["status"], Status.ERROR)
        self.assertIn("не определена", response["message"])

    def test_check_disabled_skips_handshake(self):
        session, sock = make_session(allowed=[])
        self.assertTrue(session._check_client_version())
        self.assertEqual(sock.sent, bytearray())


class ClientVersionCheckTests(unittest.TestCase):
    def setUp(self):
        self.client = FileClient(config=ClientConfig())
        self.client.conn = Mock()

    def test_skipped_when_server_does_not_request(self):
        self.assertIsNone(self.client._check_server_version({}))
        self.client.conn.send.assert_not_called()

    def test_sends_client_version(self):
        self.client.conn.receive.return_value = {"status": Status.SUCCESS}
        self.assertIsNone(self.client._check_server_version({"version_check": True}))

        self.client.conn.send.assert_called_once_with(
            {"command": Command.HELLO, "version": CLIENT_VERSION}
        )
        self.client.conn.close.assert_not_called()

    def test_rejection_message_returned(self):
        message = "Версия клиента (1.0.0) не поддерживается сервером"
        self.client.conn.receive.return_value = {"status": Status.ERROR, "message": message}

        self.assertEqual(self.client._check_server_version({"version_check": True}), message)
        self.client.conn.close.assert_called_once()

    def test_network_error_returned(self):
        self.client.conn.receive.return_value = {
            "status": Status.ERROR, "message": "Таймаут", "_error_kind": "timeout",
        }

        result = self.client._check_server_version({"version_check": True})
        self.assertIn("Таймаут", result)
        self.client.conn.close.assert_called_once()


class ServerConfigVersionTests(unittest.TestCase):
    def _load(self, value):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "server_config.json"
            path.write_text(
                json.dumps({"versions_config": {"allowed_client_versions": value}}),
                encoding="utf-8",
            )
            config = ServerConfig()
            config.load(path)
        return config

    def test_versions_loaded_and_trimmed(self):
        config = self._load([" 2.0.0 ", "2.1.0"])
        self.assertEqual(config.allowed_client_versions, ["2.0.0", "2.1.0"])

    def test_invalid_versions_disable_check(self):
        for value in ("2.0.0", [1], [""], [None]):
            with self.subTest(value=value):
                self.assertEqual(self._load(value).allowed_client_versions, [])

    def test_missing_key_disables_check(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "server_config.json"
            path.write_text("{}", encoding="utf-8")
            config = ServerConfig()
            config.load(path)
        self.assertEqual(config.allowed_client_versions, [])


if __name__ == "__main__":
    unittest.main()
