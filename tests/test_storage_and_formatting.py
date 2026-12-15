import json
import struct
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

from client.gui.formatting import (
    format_modified,
    format_size,
    format_size_text,
    format_total_size,
    parse_modified,
)
from server.config import ServerConfig
from server.handlers import CommandHandler
from server.storage import FileStorage


class StorageTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.config = SimpleNamespace(upload_dir=root / "files", temp_dir=root / "files" / "tmp")
        self.storage = FileStorage(self.config)
        self.files = self.config.upload_dir

    def test_directories_created(self):
        self.assertTrue(self.config.upload_dir.is_dir())
        self.assertTrue(self.config.temp_dir.is_dir())

    def test_is_safe_path(self):
        (self.files / "ok.txt").write_bytes(b"1")
        for name in ("ok.txt", "new.txt"):
            self.assertTrue(self.storage.is_safe_path(name), name)
        for name in ("..", "../x.txt", "a/b.txt", "tmp", "aux.txt", "", None):
            self.assertFalse(self.storage.is_safe_path(name), repr(name))

    def test_list_files_and_totals_skip_dirs_and_bad_names(self):
        (self.files / "a.txt").write_bytes(b"123")
        (self.files / "b.txt").write_bytes(b"45")
        (self.files / ".x.slanfm.part").write_bytes(b"zzz")
        (self.files / "sub").mkdir()
        listed = {f["name"]: f["size"] for f in self.storage.list_files()}
        self.assertEqual(listed, {"a.txt": 3, "b.txt": 2})
        self.assertEqual(self.storage.totals(), (2, 5))

    def test_cleanup_temp_dir_removes_only_files(self):
        stale = self.config.temp_dir / "x.part"
        stale.write_bytes(b"1")
        nested = self.config.temp_dir / "nested"
        nested.mkdir()
        self.storage.cleanup_temp_dir()
        self.assertFalse(stale.exists())
        self.assertTrue(nested.exists())


class FileLimitTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.config = ServerConfig()
        self.config.upload_dir = Path(tmp.name) / "files"
        self.config.max_files_quantity_enabled = True
        self.config.max_files_quantity = 2
        self.storage = FileStorage(self.config)
        self.handler = CommandHandler(self.config, self.storage, Mock(), Mock())

    def _create_files(self, *names):
        for name in names:
            (self.storage.files_dir / name).write_bytes(b"x")

    @staticmethod
    def _upload(filename):
        return {"filename": filename, "size": 1}

    def test_new_file_rejected_at_limit(self):
        self._create_files("a.txt", "b.txt")
        params, rejection = self.handler._validate_upload(self._upload("c.txt"))
        self.assertIsNone(params)
        self.assertEqual(rejection["status"], "error")
        self.assertIn("лимит", rejection["message"].lower())
        self.assertIn("2", rejection["message"])

    def test_new_file_allowed_below_limit(self):
        self._create_files("a.txt")
        self.assertEqual(self.handler._validate_upload(self._upload("b.txt")), (("b.txt", 1), None))

    def test_existing_file_can_be_overwritten_at_limit(self):
        self._create_files("a.txt", "b.txt")
        self.assertEqual(self.handler._validate_upload(self._upload("a.txt")), (("a.txt", 1), None))

    def test_disabled_limit_allows_new_file(self):
        self.config.max_files_quantity_enabled = False
        self._create_files("a.txt", "b.txt")
        self.assertEqual(self.handler._validate_upload(self._upload("c.txt")), (("c.txt", 1), None))

    def test_save_file_rejects_when_limit_reached(self):
        self._create_files("a.txt", "b.txt")
        tmp_path = self.storage.temp_dir / "upload.part"
        tmp_path.write_bytes(b"x")
        self.assertFalse(self.storage.save_file(tmp_path, "c.txt"))
        self.assertFalse((self.storage.files_dir / "c.txt").exists())
        self.assertTrue(tmp_path.exists())

    def test_upload_response_contains_limit_message(self):
        self._create_files("a.txt", "b.txt")
        sock = Mock()
        self.handler.handle_upload(sock, self._upload("c.txt"))
        payload = sock.sendall.call_args.args[0]
        length = struct.unpack(">I", payload[:4])[0]
        response = json.loads(payload[4:4 + length].decode("utf-8"))
        self.assertEqual(response["status"], "error")
        self.assertIn("Достигнут лимит количества файлов на сервере (максимум: 2)", response["message"])
        self.assertIn("Удалите существующие файлы", response["message"])


class FormattingTests(unittest.TestCase):
    def test_format_size(self):
        cases = {
            0: (0, "B"),
            1023: (1023, "B"),
            1024: (1, "KB"),
            1024**2: (1, "MB"),
            5 * 1024**3: (5, "GB"),
            1024**4: (1, "TB"),
            2048 * 1024**4: (2048, "TB"),
        }
        for size, expected in cases.items():
            with self.subTest(size=size):
                self.assertEqual(format_size(size), expected)

    def test_format_size_text(self):
        self.assertEqual(format_size_text(2048), "2 KB")

    def test_format_total_size(self):
        self.assertEqual(format_total_size(512.4), (512, "MB"))
        self.assertEqual(format_total_size(1024), (1024, "MB"))
        self.assertEqual(format_total_size(2048), (2.0, "GB"))

    def test_format_modified_fallbacks(self):
        self.assertEqual(format_modified(None), "неизвестно")
        self.assertEqual(format_modified(""), "неизвестно")
        self.assertEqual(format_modified("вчера"), "вчера")

    def test_modified_roundtrip_to_minute(self):
        ts = 1_700_000_000
        text = format_modified(ts)
        self.assertAlmostEqual(parse_modified(text), ts, delta=60)

    def test_parse_modified_invalid(self):
        for value in (None, "", "неизвестно", "garbage", "99.99.9999 25:61"):
            with self.subTest(value=value):
                self.assertEqual(parse_modified(value), 0)
