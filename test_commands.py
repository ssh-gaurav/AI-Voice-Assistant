import unittest

from app import route_command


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


if __name__ == "__main__":
    unittest.main()
