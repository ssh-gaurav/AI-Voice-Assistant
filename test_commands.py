import unittest
import tempfile
import os
from pathlib import Path

from app import route_command, newest_pdf


class CommandRoutingTests(unittest.TestCase):
    def test_open_app(self):
        self.assertEqual(route_command("Open Notepad"), ("open", "notepad"))

    def test_wake_prefix(self):
        self.assertEqual(route_command("Hey Jarvis, what is the time?"), ("time", ""))

    def test_find_folder(self):
        self.assertEqual(route_command("Find invoice in Downloads"), ("find", "invoice|downloads"))

    def test_type_keeps_case(self):
        self.assertEqual(route_command("Type Hello World"), ("type", "Hello World"))

    def test_unknown_does_not_execute(self):
        self.assertEqual(route_command("delete all files")[0], "unknown")

    def test_end_followup(self):
        self.assertEqual(route_command("That's all"), ("done", ""))

    def test_multistep_pdf_command(self):
        self.assertEqual(
            route_command("Find the newest PDF in Downloads and open it"),
            ("open_latest_pdf", "downloads"),
        )
        self.assertEqual(
            route_command("Open my latest PDF"),
            ("open_latest_pdf", "downloads"),
        )
        self.assertEqual(
            route_command("Find the newest PDF and download and open it."),
            ("open_latest_pdf", "downloads"),
        )
        self.assertEqual(
            route_command("Find the newest PDF in download and open it."),
            ("open_latest_pdf", "downloads"),
        )
        self.assertEqual(
            route_command("Find the newest PDFs and download and open it."),
            ("open_latest_pdf", "downloads"),
        )

    def test_newest_pdf_uses_modified_time(self):
        with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as folder:
            root = Path(folder)
            older = root / "older.pdf"
            newer = root / "subfolder" / "newer.PDF"
            newer.parent.mkdir()
            older.write_bytes(b"older")
            newer.write_bytes(b"newer")
            os.utime(older, (100, 100))
            os.utime(newer, (200, 200))
            self.assertEqual(newest_pdf(root), newer)


if __name__ == "__main__":
    unittest.main()
