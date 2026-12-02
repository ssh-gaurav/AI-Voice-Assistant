import os
import tempfile
import unittest
from pathlib import Path
from file_actions import FileSession
from planner import run_tools, validate_plan


class ConversationTests(unittest.TestCase):
    def test_search_select_open_and_clear(self):
        with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as folder:
            root = Path(folder)
            for name, modified in [('resume-old.pdf', 100), ('resume-new.pdf', 200)]:
                path = root/name
                path.write_bytes(b'test')
                os.utime(path, (modified, modified))
            opened = []
            session = FileSession({'downloads': root}, opened.append)
            actions = iter([{'action': 'search_files', 'argument': 'resume|downloads'}, None])
            def fake(text, context, observations):
                step = next(actions)
                return validate_plan({'message': '', 'steps': [step] if step else []})
            run_tools('find resume', session, None, lambda _: None, fake)
            self.assertEqual(len(session.results), 2)
            session.handle('Which one is the newest?')
            session.handle('Open that one')
            self.assertEqual(opened, [str(root/'resume-new.pdf')])
            session.remember('find resume', 'Found two')
            self.assertEqual(len(session.snapshot()['recent_conversation']), 1)
            session.clear()
            self.assertEqual(session.snapshot()['files'], [])
            self.assertEqual(session.history, [])

    def test_repeated_tool_stops(self):
        session = FileSession(opener=lambda _: None)
        plan = {'message': '', 'steps': [{'action': 'time', 'argument': ''}]}
        calls = []
        def execute(action, arg):
            calls.append(action)
            return 'time'
        result = run_tools('time', session, execute, lambda _: None, lambda *a, **k: plan)
        self.assertEqual(calls, ['time'])
        self.assertIn('repeated', result)
