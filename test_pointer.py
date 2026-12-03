import unittest
from jarvis_pointer import phase_for_status


class PointerTests(unittest.TestCase):
    def test_activity_states(self):
        for message, phase in [('Loading local speech model...', 'idle'),
                               ("Ready. Say Hey Jarvis", 'idle'),
                               ('Wake word detected. Speak after the beep.', 'listening'),
                               ('Transcribing...', 'thinking'),
                               ('Action: open', 'acting'),
                               ('Speaking...', 'speaking'),
                               ('Opened browser.\n\nYou can say another command now (10 seconds).', 'listening'),
                               ("Okay.\n\nReady. Say Hey Jarvis", 'idle')]:
            self.assertEqual(phase_for_status(message),phase)
