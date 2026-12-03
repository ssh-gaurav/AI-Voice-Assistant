import json
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch
from task_control import TaskControl, CURRENT, Cancelled, wait_for_request
from file_actions import FileSession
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
