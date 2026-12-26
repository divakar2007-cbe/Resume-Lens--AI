"""Tests for environment configuration and the upload size limit."""
import importlib
import os
import unittest
from unittest import mock

from services import config, parser
from services.parser import ResumeParsingError, extract_text


class _Upload:
    def __init__(self, data, name):
        self._d, self.name = data, name

    def getvalue(self):
        return self._d


class TestConfigHelpers(unittest.TestCase):
    def test_bool_parsing(self):
        for raw, expected in [("1", True), ("true", True), ("YES", True), ("0", False), ("off", False)]:
            with mock.patch.dict(os.environ, {"X_FLAG": raw}):
                self.assertEqual(config._env_bool("X_FLAG"), expected)
        self.assertFalse(config._env_bool("X_UNSET_FLAG"))
        with mock.patch.dict(os.environ, {"X_FLAG": "unexpected"}):
            self.assertTrue(config._env_bool("X_FLAG", True))

    def test_int_parsing_falls_back_on_garbage(self):
        with mock.patch.dict(os.environ, {"X_NUM": "abc"}):
            self.assertEqual(config._env_int("X_NUM", 7), 7)
        with mock.patch.dict(os.environ, {"X_NUM": "12"}):
            self.assertEqual(config._env_int("X_NUM", 7), 12)

    def test_login_is_on_by_default(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            importlib.reload(config)
            self.assertTrue(config.REQUIRE_LOGIN)


class TestUploadLimit(unittest.TestCase):
    def test_oversized_file_is_rejected_with_clear_message(self):
        with mock.patch.object(parser, "MAX_UPLOAD_MB", 1):
            with self.assertRaises(ResumeParsingError) as ctx:
                extract_text(_Upload(b"a" * (1024 * 1024 + 1), "big.txt"))
        self.assertIn("1 MB upload limit", str(ctx.exception))

    def test_file_under_limit_is_accepted(self):
        self.assertEqual(extract_text(_Upload(b"hello resume", "ok.txt")), "hello resume")


if __name__ == "__main__":
    unittest.main()


class TestNoResumeContentInLogs(unittest.TestCase):
    def test_corrupt_pdf_does_not_log_file_bytes(self):
        import logging
        records = []

        class _Capture(logging.Handler):
            def emit(self, record):
                records.append(record.getMessage())

        handler = _Capture(level=logging.DEBUG)
        root = logging.getLogger()
        root.addHandler(handler)
        try:
            with self.assertRaises(ResumeParsingError):
                extract_text(_Upload(b"SECRET-RESUME-CONTENT not a pdf", "bad.pdf"))
        finally:
            root.removeHandler(handler)
        self.assertFalse([r for r in records if "SECRET-RESUME" in r or "invalid pdf header" in r])
