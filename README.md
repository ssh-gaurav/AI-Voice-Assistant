# Jarvis V1

A local Windows voice assistant prototype. Say **"Hey Jarvis"**, wait for the beep, then say a supported command. After each answer, you can give another command within 10 seconds without repeating the wake phrase. Wake-word detection and speech transcription run on this PC.

## Run

Double-click `run.bat`. On the first run, it creates a Python virtual environment, installs dependencies, and downloads the wake-word and speech models. An internet connection is required for that first setup. Later runs use the cached models.

Keep the small Jarvis window open. Windows must allow desktop apps to access the microphone. Close the window or say "stop listening" after the wake cue to end the app.

## Supported commands

- "Open Notepad"
- "Open Calculator"
- "Open browser"
- "Open VS Code" (requires the `code` command on PATH)
- "What is the time?"
- "Find invoice in Downloads" (also Desktop or Documents; searches up to 10,000 files and shows the first 10 matches)
- "Find the newest PDF in Downloads and open it" (also "Open my latest PDF")
- "Type hello world" (types into the active window; ASCII text only)
- "Stop listening"
- "That's all" (ends the follow-up window and returns to waiting for "Hey Jarvis")

After the wake phrase, pause until the beep before speaking the command. The wake model recognizes **"Hey Jarvis"**; "Hello Jarvis" is not guaranteed to activate it.

## Troubleshooting

- Run `run.bat` in a PowerShell window to see errors. Errors are also written to `assistant.log`.
- If the wake word is not detected, check the Windows microphone permission and selected default input device. You can test transcription without the wake model with ` .venv\Scripts\python.exe app.py --once`.
- Test command routing without a microphone using ` .venv\Scripts\python.exe app.py --text "what is the time"`.
- If a microphone is occupied by another app, close that app and restart Jarvis.
- If wake detection triggers too often, raise `WAKE_THRESHOLD` in `app.py`; if it misses your voice, lower it slightly.

## Version 1 limits

The command set is fixed. The newest-PDF command searches Downloads and its subfolders, then opens the most recently modified PDF with your default PDF app. It scans at most 10,000 files. UI typing depends on which window is active; select the target window before speaking the command. The spoken response confirms an action was launched, but some external apps may take time to open. Cloud planning, coding edits, study workflows, and broad multi-step automation are future additions.

## Sources

- [openWakeWord](https://github.com/dscripka/openWakeWord)
- [faster-whisper](https://github.com/SYSTRAN/faster-whisper)
