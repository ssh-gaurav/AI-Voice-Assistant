"""Synchronous Windows speech; each call owns its COM lifecycle."""


def speak(text: str, cancel=None) -> None:
    import pythoncom
    import win32com.client

    pythoncom.CoInitialize()
    try:
        voice = win32com.client.Dispatch('SAPI.SpVoice')
        voice.Rate = 0
        # Speak results but keep full filesystem paths on screen.
        lines = [line for line in text.splitlines()
                 if line.strip() and not (len(line) > 2 and line[1:3] == ':\\')]
        voice.Speak(' '.join(lines)[:1000], 1)
        while not voice.WaitUntilDone(100):
            if cancel and cancel.is_set():
                voice.Speak('', 3)
                break
    finally:
        pythoncom.CoUninitialize()
