import io
import json
import logging
import socket
import struct
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import Mock, patch

from client.client import FileClient
from client.config import ClientConfig
from protocol.filenames import is_valid_filename
from protocol.protocol import MessageTooLarge, recv_message, send_chunk, send_message
from server.auth import AuthRateLimiter, AuthSessionCounter
from server.config import ServerConfig
from server.logsafe import SafeFormatter
from server.session import ClientSession, _DeadlineSocket


class ProtocolTests(unittest.TestCase):
    def test_frame_writes(self):
        sock = Mock()
        send_message(sock, {})
        sock.sendall.assert_called_once_with(struct.pack('>I', 2) + b'{}')
        sock.reset_mock()
        send_chunk(sock, b'abc')
        self.assertEqual([call.args[0] for call in sock.sendall.call_args_list],
                         [struct.pack('>I', 3), b'abc'])

    def test_json_limit_before_body(self):
        sock = Mock()
        sock.recv.return_value = struct.pack('>I', 9)
        with self.assertRaises(MessageTooLarge):
            recv_message(sock, max_size=8)
        sock.recv.assert_called_once_with(4)

    def test_filename_policy(self):
        for name in ('a' * 255, 'Отчёт (1) [копия].txt', 'e\u0301.txt'):
            self.assertTrue(is_valid_filename(name), name)
        for name in (None, '', '.', '..', 'a/b', 'a\\b', 'f:ads', 'aux.txt', 'CoM¹.a',
                     'LPT1 .txt', 'foo.', 'x ', 'a\x00', 'a\n', 'a\u202e', 'я' * 128):
            self.assertFalse(is_valid_filename(name), repr(name))

    def test_exception_and_message_stay_on_one_log_line(self):
        output = io.StringIO()
        handler = logging.StreamHandler(output)
        handler.setFormatter(SafeFormatter())
        logger = logging.Logger('test')
        logger.addHandler(handler)
        try:
            raise ValueError('a\nb')
        except ValueError:
            logger.exception('Файл %s', 'x\r\u2028z')
        self.assertEqual(len(output.getvalue().splitlines()), 1)
        self.assertIn(r'x\r\u2028z', output.getvalue())
        self.assertIn(r'a\nb', output.getvalue())


class DownloadTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.directory = Path(tmp.name)
        self.file = self.directory / 'report.txt'
        self.file.write_bytes(b'old')
        self.client = FileClient(config=ClientConfig(), download_dir=self.directory)
        self.client.conn = Mock()
        self.client.chunk_size = 3
        self.client.max_file_size = 4

    def test_bad_sizes_rejected_before_ready(self):
        for fields in ({}, {'size': True}, {'size': -1}, {'size': 5}, {'size': '3'}, {'size': 1.5}):
            with self.subTest(fields=fields):
                conn = self.client.conn
                conn.reset_mock()
                conn.receive.return_value = {'status': 'success', **fields}
                self.assertIsNot(self.client.download_file(self.file.name), True)
                conn.send.assert_called_once()
                conn.receive_exact.assert_not_called()
                conn.close.assert_called_once()
                self.assertEqual(self.file.read_bytes(), b'old')

    def test_chunk_rejection_preserves_destination(self):
        for first, last in ((0, 0), (0, 4), (3, 2)):
            with self.subTest(first=first, last=last):
                conn = self.client.conn
                conn.reset_mock()
                conn.receive.return_value = {'status': 'success', 'size': 4}
                replies = [struct.pack('>I', first), b'abc'] if first else []
                replies.append(struct.pack('>I', last))
                conn.receive_exact.side_effect = replies
                self.assertIsNot(self.client.download_file(self.file.name), True)
                self.assertEqual(conn.receive_exact.call_count, len(replies))
                conn.close.assert_called_once()
                self.assertEqual(list(self.directory.iterdir()), [self.file])
                self.assertEqual(self.file.read_bytes(), b'old')

    def test_init_uses_server_file_limit(self):
        params = {'chunk_size': 1024, 'timeout': 10, 'max_file_size': 5 * 1024**3}
        self.assertIsNone(self.client._apply_server_limits(params))
        self.assertEqual(self.client.max_file_size, params['max_file_size'])
        params['max_file_size'] = 10
        self.assertIsNone(self.client._apply_server_limits(params))
        self.assertEqual(self.client.max_file_size, 10)


class AuthTests(unittest.TestCase):
    def setUp(self):
        self.cfg = ServerConfig()
        self.cfg.auth_token = 'valid'
        self.cfg.auth_max_attempts = 2
        self.cfg.auth_global_max_attempts = 3
        self.limiter = AuthRateLimiter(self.cfg)

    def test_parallel_reservation(self):
        barrier = threading.Barrier(6)

        def attempt(_):
            barrier.wait(timeout=5)
            return self.limiter.verify('peer', 'wrong')

        with patch('server.auth.token_matches', return_value=False) as compare:
            with ThreadPoolExecutor(max_workers=6) as workers:
                results = list(workers.map(attempt, range(6)))
        self.assertEqual(compare.call_count, self.cfg.auth_max_attempts)
        self.assertEqual(sum(r.allowed for r in results), self.cfg.auth_max_attempts)

    def test_ip_threshold_counts_toward_global_and_success_rolls_back(self):
        with patch('server.auth.time.monotonic', return_value=100):
            self.limiter.verify('one', 'wrong')
            self.assertTrue(self.limiter.verify('one', 'valid').authenticated)
            self.limiter.verify('two', 'wrong')
            self.assertEqual(self.limiter.verify('two', 'wrong').lockout, self.cfg.auth_lockout)
            self.assertFalse(self.limiter.verify('three', 'valid').allowed)
        with patch('server.auth.time.monotonic', return_value=101 + self.cfg.auth_lockout):
            self.assertTrue(self.limiter.verify('three', 'valid').authenticated)


class AuthSessionCounterTests(unittest.TestCase):
    def setUp(self):
        self.cfg = ServerConfig()
        self.cfg.max_pending_sessions = 2
        self.counter = AuthSessionCounter(self.cfg)

    def test_limit_and_release(self):
        self.assertTrue(self.counter.try_acquire())
        self.assertTrue(self.counter.try_acquire())
        self.assertFalse(self.counter.try_acquire())
        self.counter.release()
        self.assertTrue(self.counter.try_acquire())

    def test_parallel_capacity(self):
        barrier = threading.Barrier(6)

        def attempt(_):
            barrier.wait(timeout=5)
            return self.counter.try_acquire()

        with ThreadPoolExecutor(max_workers=6) as workers:
            results = list(workers.map(attempt, range(6)))
        self.assertEqual(sum(results), 2)


class AuthSessionFlowTests(unittest.TestCase):
    def make_session(self):
        config = ServerConfig()
        config.auth_token = 'secret'
        config.max_pending_sessions = 1
        counter = Mock()
        counter.count = 0
        counter.try_acquire.return_value = True
        auth_counter = AuthSessionCounter(config)
        sock = Mock()
        session = ClientSession(
            sock, ('127.0.0.1', 1234), None, config, None, None, counter, auth_counter
        )
        return session, counter, auth_counter

    def test_pending_limit_rejects_before_tls(self):
        session, counter, auth_counter = self.make_session()
        self.assertTrue(auth_counter.try_acquire())
        with patch.object(session, '_negotiate_tls') as negotiate:
            session.run()
        negotiate.assert_not_called()
        counter.try_acquire.assert_not_called()
        self.assertEqual(auth_counter.count, 1)

    def test_successful_auth_releases_pending_and_acquires_client_slot(self):
        session, counter, auth_counter = self.make_session()
        with patch.object(session, '_negotiate_tls', return_value=True), \
                patch.object(session, '_check_client_version', return_value=True), \
                patch.object(session, '_authenticate', return_value=True), \
                patch.object(session, '_command_loop'):
            session.run()
        self.assertEqual(auth_counter.count, 0)
        counter.try_acquire.assert_called_once()
        counter.release.assert_called_once()

    def test_failed_auth_releases_pending_without_client_slot(self):
        session, counter, auth_counter = self.make_session()
        with patch.object(session, '_negotiate_tls', return_value=True), \
                patch.object(session, '_check_client_version', return_value=True), \
                patch.object(session, '_authenticate', return_value=False), \
                patch.object(session, '_command_loop'):
            session.run()
        self.assertEqual(auth_counter.count, 0)
        counter.try_acquire.assert_not_called()
        counter.release.assert_not_called()

    def test_client_limit_reached_after_auth_releases_pending(self):
        session, counter, auth_counter = self.make_session()
        counter.try_acquire.return_value = False
        with patch.object(session, '_negotiate_tls', return_value=True), \
                patch.object(session, '_check_client_version', return_value=True), \
                patch.object(session, '_authenticate', return_value=True), \
                patch.object(session, '_command_loop'):
            session.run()
        self.assertEqual(auth_counter.count, 0)
        counter.try_acquire.assert_called_once()
        counter.release.assert_not_called()

    def test_hello_and_auth_share_one_deadline(self):
        session, _, _ = self.make_session()
        session.config.handshake_timeout = 7
        seen = []

        def allow(sock=None):
            seen.append(sock)
            return True

        with patch("server.session.time.monotonic", return_value=100.0), \
                patch.object(session, '_negotiate_tls', return_value=True), \
                patch.object(session, '_check_client_version', side_effect=allow), \
                patch.object(session, '_authenticate', side_effect=allow), \
                patch.object(session, '_command_loop'):
            session.run()

        self.assertEqual(len(seen), 2)
        self.assertIs(seen[0], seen[1])
        self.assertIsInstance(seen[0], _DeadlineSocket)
        self.assertEqual(seen[0]._deadline, 107.0)


class HandshakeDeadlineTests(unittest.TestCase):
    def test_receive_uses_remaining_budget(self):
        raw = Mock()
        raw.recv.return_value = b"x"
        sock = _DeadlineSocket(raw, deadline=100.0)
        with patch("server.session.time.monotonic", return_value=90.0):
            self.assertEqual(sock.recv(4), b"x")
        raw.settimeout.assert_called_once_with(10.0)
        raw.recv.assert_called_once_with(4)

    def test_receive_fails_when_budget_exhausted(self):
        raw = Mock()
        sock = _DeadlineSocket(raw, deadline=100.0)
        with patch("server.session.time.monotonic", return_value=100.0):
            with self.assertRaises(socket.timeout):
                sock.recv(4)
        raw.settimeout.assert_not_called()
        raw.recv.assert_not_called()



class ServerSectionConfigTests(unittest.TestCase):
    def test_sectioned_keys_are_loaded(self):
        data = {
            "network_config": {"host": "127.0.0.1", "port": 7000},
            "files_config": {
                "max_files_quantity_enabled": True,
                "max_files_quantity": 42,
            },
            "authentication_config": {
                "auth_token": "secret",
                "handshake_timeout": 15,
                "max_pending_sessions": 3,
            },
            "clients_config": {"clients_limit_enabled": True, "clients_limit": 7},
        }
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "server_config.json"
            path.write_text(json.dumps(data), encoding="utf-8")
            config = ServerConfig()
            config.load(path)

        self.assertEqual(config.host, "127.0.0.1")
        self.assertEqual(config.port, 7000)
        self.assertTrue(config.max_files_quantity_enabled)
        self.assertEqual(config.max_files_quantity, 42)
        self.assertEqual(config.auth_token, "secret")
        self.assertEqual(config.handshake_timeout, 15)
        self.assertEqual(config.max_pending_sessions, 3)
        self.assertTrue(config.clients_limit_enabled)
        self.assertEqual(config.clients_limit, 7)

