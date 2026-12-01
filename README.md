# Jarvis V1

A local Windows voice assistant prototype. Say **"Hey Jarvis"**, wait for the beep, then say a supported command. After each answer, you can give another command within 10 seconds without repeating the wake phrase. Wake-word detection and speech transcription run on this PC.

## Run

Double-click `run.bat`. On the first run, it creates a Python virtual environment, installs dependencies, and downloads the wake-word and speech models. An internet connection is required for that first setup. Later runs use the cached models.

Keep the small Jarvis window open. Windows must allow desktop apps to access the microphone. Close the window or say "stop listening" after the wake cue to end the app.

## Supported commands

- "Open Notepad"
- "Open my resume from Documents" (searches supported document types; if several match, choose with "open number two")
- "Open invoice" (searches Downloads, Documents, and Desktop; bounded to 10,000 files)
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

## Local Qwen planner

File searches now return structured results remembered during the current session. Try "Find my resume in Downloads", "Which one is the newest?", then "Open that one". The newest choice uses file modification time. "That's all" clears recent conversation, search results, and selection; closing Jarvis also clears them. A listening timeout keeps that context available for the next wake phrase. No conversation database is saved, although the existing diagnostic log still records transcripts.

Qwen can call search_files, select_newest, and open_result one at a time, receiving actual results before deciding its next step. Other tools remain validated. The loop stops after four actions or a repeated tool call. Searches retain the five newest matching supported files within the 10,000-file scan limit. The selected result is rechecked before opening. Recent context is limited to six exchanges; the model still unloads after each inference to save RAM.

Install Ollama and download `qwen3:1.7b` with `ollama pull qwen3:1.7b`. Keep the Ollama service running. Requests outside the fixed command list are sent only to the local Ollama endpoint. No paid API is used.

Try "Launch my text editor and tell me the time" or "Show the most recent PDF I downloaded". The planner can choose up to three actions: open an allowed app, report time, search filenames in Desktop/Documents/Downloads, or open the latest PDF in Downloads. It cannot open arbitrary search results or move/delete files. Each proposed action is validated before execution.

The model unloads after each response to release memory, so the next request may take longer to load. Basic commands work without Ollama. Test planning from a terminal with `.venv\Scripts\python.exe app.py --text "Show the most recent PDF I downloaded"` (this executes the requested action).

## Troubleshooting

- Run `run.bat` in a PowerShell window to see errors. Errors are also written to `assistant.log`.
- If the wake word is not detected, check the Windows microphone permission and selected default input device. You can test transcription without the wake model with ` .venv\Scripts\python.exe app.py --once`.
- Test command routing without a microphone using ` .venv\Scripts\python.exe app.py --text "what is the time"`.
- If a microphone is occupied by another app, close that app and restart Jarvis.
- If wake detection triggers too often, raise `WAKE_THRESHOLD` in `app.py`; if it misses your voice, lower it slightly.

## Version 1 limits

General file opening supports PDF, text, Markdown, DOCX, XLSX, CSV, PPTX, PNG, JPG, MP3 and MP4 files. It uses filename matching and the default Windows application. It does not search entire drives or file contents. Numbered file choices stay in memory until "That's all" or restart. See PROJECT_GOAL.md for the broader automation direction.

The command set is fixed. The newest-PDF command searches Downloads and its subfolders, then opens the most recently modified PDF with your default PDF app. It scans at most 10,000 files. UI typing depends on which window is active; select the target window before speaking the command. The spoken response confirms an action was launched, but some external apps may take time to open. Cloud planning, coding edits, study workflows, and broad multi-step automation are future additions.

## Sources

- [openWakeWord](https://github.com/dscripka/openWakeWord)
- [faster-whisper](https://github.com/SYSTRAN/faster-whisper)
