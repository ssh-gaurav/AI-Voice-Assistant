import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from desktop_tools import parse_desktop, browser_search, open_website, save_code
from file_actions import FileSession
from planner import validate_plan


class DesktopTests(unittest.TestCase):
    def test_routing(self):
        self.assertEqual(parse_desktop('Open Google Chrome & Search YouTube'), ('named_browser_search','chrome|google|YouTube'))
        self.assertEqual(parse_desktop('Open browser & search you do'), ('web_search','google|you do'))
        self.assertEqual(parse_desktop('Open browser and search for Python tutorials'), ('web_search','google|Python tutorials'))
        self.assertEqual(parse_desktop('Search for music on YouTube'), ('web_search','youtube|music'))
        self.assertEqual(parse_desktop('Search YouTube for guitar lessons'), ('web_search','youtube|guitar lessons'))
        self.assertEqual(parse_desktop('Write a Python program to add two numbers in VS Code'), ('draft_code','Python program to add two numbers'))
        self.assertEqual(parse_desktop('Switch to Notepad'), ('window','focus|Notepad'))

    def test_search_encoding_and_website_restriction(self):
        with patch('desktop_tools.webbrowser.open', return_value=True) as browser:
            browser_search('C++ & Python')
            self.assertIn('C%2B%2B+%26+Python', browser.call_args.args[0])
            open_website('github')
            self.assertEqual(browser.call_args.args[0], 'https://github.com')
            with self.assertRaises(ValueError):
                open_website('file:///C:/Windows/system.ini')

    def test_code_saved_without_execution_or_overwrite(self):
        with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as folder:
            root=Path(folder)
            path=save_code({'filename':'hello.py','content':'print("Hello")'}, root)
            self.assertTrue(path.is_relative_to(root))
            self.assertEqual(path.read_text(), 'print("Hello")')
            second = save_code({'filename':'hello.py','content':'print("different")'}, root)
            self.assertNotEqual(path,second)
            self.assertEqual(path.read_text(),'print("Hello")')
            with self.assertRaises(ValueError):
                save_code({'filename':'../escape.py','content':'print(1)'}, root)
            with self.assertRaises(SyntaxError):
                save_code({'filename':'broken.py','content':'if ('}, root)

    def test_system_search_excludes_secrets(self):
        with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as folder:
            root=Path(folder)
            (root/'demo.txt').write_text('public')
            (root/'demo-passwords.txt').write_text('private')
            (root/'private').mkdir()
            (root/'private'/'demo.txt').write_text('private')
            session=FileSession({'downloads':root},lambda _:None)
            result=session.search('demo','system')
            self.assertEqual([f['name'] for f in result['files']], ['demo.txt'])
            self.assertIn('Opening', session.handle('Open demo on my computer'))

    def test_new_tools_integrated_with_voice_handler(self):
        from app import handle_request
        with patch('desktop_tools.webbrowser.open', return_value=True) as browser:
            answer = handle_request('Open browser and search for Python tutorials', lambda _: None)
            self.assertIn('Opened google', answer)
            self.assertIn('Python+tutorials', browser.call_args.args[0])
        with patch('desktop_tools.draft_code', return_value='Created code draft') as draft:
            self.assertEqual(handle_request('Write a Python program to add numbers in VS Code', lambda _: None), 'Created code draft')
            draft.assert_called_once()

    def test_planner_new_actions(self):
        for action,arg in [('web_search','google|python'), ('draft_code','make a calculator'), ('window','maximize|Notepad')]:
            validate_plan({'message':'','steps':[{'action':action,'argument':arg}]})
        with self.assertRaises(ValueError):
            validate_plan({'message':'','steps':[{'action':'web_search','argument':'shell|whoami'}]})
