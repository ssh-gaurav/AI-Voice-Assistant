import json
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch
from task_control import TaskControl, CURRENT, Cancelled, wait_for_request
from file_actions import FileSession
from file_changes import change_file
from browser_tools import public_url, extract_page
from desktop_tools import parse_desktop
from planner import validate_plan, run_tools


class ControlTests(unittest.TestCase):
    def test_recording_does_not_cut_off_a_late_followup(self):
        import queue
        import numpy as np
        from app import record_command, FRAME_SAMPLES
        audio=queue.Queue()
        for _ in range(44):
            audio.put(np.zeros(FRAME_SAMPLES,dtype=np.int16))
        for _ in range(6):
            audio.put(np.full(FRAME_SAMPLES,1000,dtype=np.int16))
        for _ in range(12):
            audio.put(np.zeros(FRAME_SAMPLES,dtype=np.int16))
        samples=record_command(audio,lambda _:None,max_seconds=4)
        self.assertGreater(len(samples),4*16000)
        self.assertEqual(np.count_nonzero(samples),6*FRAME_SAMPLES)
    def test_typed_worker_without_microphone(self):
        from app import voice_loop
        control=TaskControl()
        stop=threading.Event()
        messages=[]
        control.commands.put('hi')
        def status(message):
            messages.append(message)
            if message.startswith('Hello.'):
                stop.set()
        with patch('speech_output.speak'):
            worker=threading.Thread(target=voice_loop,args=(status,stop,False,control,True))
            worker.start()
            worker.join(timeout=3)
        self.assertFalse(worker.is_alive())
        self.assertTrue(any(m.startswith('Hello.') for m in messages))
    def test_cancel_inference_wait_does_not_deliver_late_result(self):
        control=TaskControl()
        token=CURRENT.set(control)
        try:
            timer=threading.Timer(.05,control.cancelled.set)
            timer.start()
            started=time.monotonic()
            with self.assertRaises(Cancelled):
                wait_for_request(lambda: (time.sleep(.4),'late')[1])
            self.assertLess(time.monotonic()-started,.35)
        finally:
            CURRENT.reset(token)

    def test_confirmation_requires_button_and_supports_cancel(self):
        control=TaskControl()
        def answer():
            item=control.confirmations.get(timeout=1)
            item['approved']=True
            item['ready'].set()
        worker=threading.Thread(target=answer)
        worker.start()
        self.assertTrue(control.confirm('exact path preview'))
        worker.join()
        control.cancelled.set()
        with self.assertRaises(Cancelled):
            control.confirm('must not execute')


class ChangeTests(unittest.TestCase):
    def test_no_change_without_confirmation_then_verified_copy(self):
        with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as folder:
            root=Path(folder)
            source=root/'notes.txt'
            source.write_text('original text')
            target=root/'copy.txt'
            session=FileSession({'downloads':root},lambda _:None)
            session.results=[source]
            session.selected=0
            argument=json.dumps({'operation':'copy','source':'selected','destination':str(target)})
            self.assertIn('not approved',change_file(argument,session))
            self.assertFalse(target.exists())
            with patch('file_changes.confirm',return_value=True):
                self.assertIn('Completed copy',change_file(argument,session))
            self.assertEqual(target.read_text(),'original text')
            self.assertTrue(source.exists())
            with self.assertRaises(ValueError):
                change_file(argument,session)
            self.assertFalse(list(root.glob('.jarvis-partial-*')))

    def test_rename_and_protected_destination(self):
        with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as folder:
            root=Path(folder)
            source=root/'notes.txt'
            source.write_text('notes')
            session=FileSession({'downloads':root},lambda _:None)
            session.results=[source]
            with patch('file_changes.confirm',return_value=True):
                change_file(json.dumps({'operation':'rename','source':'1','destination':str(root/'renamed.txt')}),session)
            self.assertFalse(source.exists())
            self.assertTrue((root/'renamed.txt').exists())
            with self.assertRaises(ValueError):
                change_file(json.dumps({'operation':'mkdir','destination':str(root/'secrets')}),session)


class BrowserTests(unittest.TestCase):
    def test_browser_routes(self):
        self.assertEqual(parse_desktop('read this page'),('web_read',''))
        self.assertEqual(parse_desktop('open web result two'),('web_result','2'))
        self.assertEqual(parse_desktop('search for Python and summarize the results'),('research','google|Python'))
        self.assertEqual(parse_desktop('list web results'),('web_results',''))

    def test_only_public_https(self):
        with patch('browser_tools.public_host',return_value=False):
            for url in ['file:///C:/Windows/win.ini','http://example.com','https://127.0.0.1','https://name:pass@example.com']:
                with self.assertRaises(ValueError):
                    public_url(url)
        with patch('browser_tools.public_host',return_value=True):
            self.assertEqual(public_url('https://example.com'),'https://example.com')

    def test_invalid_file_change_plan_rejected(self):
        with self.assertRaises(ValueError):
            validate_plan({'message':'','steps':[{'action':'file_change','argument':'{"operation":"delete","destination":"C:/"}'}]})

    def test_cancelled_plan_never_executes(self):
        control=TaskControl()
        token=CURRENT.set(control)
        executed=[]
        def plan(*args,**kwargs):
            control.cancelled.set()
            return {'message':'','steps':[{'action':'open','argument':'notepad'}]}
        try:
            with self.assertRaises(Cancelled):
                run_tools('open',FileSession(opener=lambda _:None),lambda *a:executed.append(a),lambda _:None,plan)
            self.assertEqual(executed,[])
        finally:
            CURRENT.reset(token)
