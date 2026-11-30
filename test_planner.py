import unittest
from planner import validate_plan


class PlanTests(unittest.TestCase):
    def test_valid_steps(self):
        validate_plan({"message": "", "steps": [
            {"action": "open", "argument": "notepad"},
            {"action": "time", "argument": ""}]})

    def test_rejects_arbitrary_execution(self):
        for action, arg in [("shell", "whoami"), ("open", "powershell"),
                            ("find", "x|C:/"), ("open_latest_pdf", "desktop")]:
            with self.assertRaises(ValueError):
                validate_plan({"message": "", "steps": [{"action": action, "argument": arg}]})

    def test_rejects_excess_steps(self):
        with self.assertRaises(ValueError):
            validate_plan({"message": "", "steps": [{"action": "time", "argument": ""}] * 4})


if __name__ == "__main__":
    unittest.main()
