import tempfile
import unittest
from pathlib import Path
from file_actions import FileSession


class FileTests(unittest.TestCase):
    def test_open_and_clarify(self):
        with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as folder:
            root = Path(folder)
            first = root/'resume.pdf'
            first.write_bytes(b'test')
            opened = []
            session = FileSession({'documents': root, 'desktop': root, 'downloads': root}, opened.append)
            self.assertIn('Opening', session.handle('Open my resume from Documents'))
            self.assertEqual(opened, [str(first)])
            self.assertIn('Opening', session.handle('From Documents Open resume'))
            self.assertIn('Opening', session.handle('From Downloads Open resume'))
            opened.clear()
            opened.append(str(first))
            (root/'resume copy.pdf').write_bytes(b'test')
            self.assertIn('Several', session.handle('Open my resume'))
            self.assertEqual(len(opened), 1)
            session.handle('Open number two')
            self.assertEqual(len(opened), 2)
            session.handle("That's all")
            self.assertEqual(session.results, [])

    def test_blocks_outside_result_and_executable(self):
        with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as folder:
            root = Path(folder)
            opened = []
            session = FileSession({'downloads': root}, opened.append)
            session.results = [root.parent/'outside.pdf']
            self.assertIn('outside', session.open_result(0))
            (root/'program.exe').write_bytes(b'test')
            self.assertIn('No supported', session.handle('Open program'))
            self.assertEqual(opened, [])
