# Jarvis 1.0 - local Windows voice assistant

Jarvis listens for **Hey Jarvis**, transcribes locally, handles routine commands directly, and uses **Qwen3 1.7B via Ollama** for flexible requests and bounded tool planning. No paid AI API is used. Web tasks need internet. This is a desktop assistant with defined tools, not unrestricted computer autonomy.

## Start and controls

Run **run.bat**, wait for Ready, say **Hey Jarvis**, wait for the beep, then speak. Give another command within 10 seconds or use the text field. **That's all** clears session context; **Stop listening** exits. Normal launches no longer reinstall packages. **start_jarvis.vbs** starts the same interface without a console after setup. Only one GUI instance can run at a time.

- **Listen once:** bypass the wake phrase for the next recording.
- **Pause mic / Resume mic:** stops/restarts the input stream. Typed commands remain available.
- **Cancel task:** stops future steps and speech. **Ctrl+Alt+Backspace** works while another app has focus; Escape cancels while Jarvis has focus. Closing Jarvis stops its worker and pointer.
- Cancellation while waiting for Qwen returns without waiting for its answer. The underlying inference may finish in the background, but its late response cannot execute actions. Already-started native actions/navigation can finish; cancellation does not undo completed work.
- **Diagnostics:** read-only checks for dependencies, input device, Ollama and model availability.
- The click-through pointer follows the mouse: yellow listening, blue thinking, green acting, purple speaking. It hides in standby and does not choose click targets.

## Commands

| Task | Examples |
| --- | --- |
| Help/time/date | Help; What is the time?; What is today's date? |
| Applications | Open Notepad; Open Calculator; Open Chrome; Open VS Code |
| Browser search | Open browser and search for Python tutorials; Open Google Chrome & search YouTube; Search YouTube for guitar lessons; Search for laptops on Bing |
| Website | Open github.com; Open YouTube |
| Read public pages | After a Jarvis search/open: Summarize this page; List web results; Open web result two. Or: Search for Python lists and summarize the results. |
| Find/open files | Find my resume in Downloads; Open CRC from Downloads; From Downloads open CRC; Open my resume on my computer |
| File follow-ups | Which one is newest?; Open that one; Open number two |
| Latest PDF | Open the latest PDF in Downloads |
| Window control | Switch to Notepad; Maximize Notepad; Minimize this window; Scroll down |
| Dictation | Type Hello World into the active app; ASCII only. Terminal/Jarvis windows are blocked. |
| Code drafts | Write a Python program to add two numbers in VS Code; Open VS Code and write a Python hello world program |
| Confirmed changes | Select a file first, then Rename it to notes.txt; Copy it to D:/Reports/copy.txt; Move it to D:/Reports/notes.txt. Or Create folder D:/Reports. |

The paths above are examples. Use typed input for precise Windows paths. Destination parents must already exist. Every file change needs the **Approve exact file change** button after showing exact paths and operation; saying yes does not approve it. Approval expires after 60 seconds. Existing files are never overwritten. Deletion is not implemented. Cross-drive copies are hash-verified before a move removes its original. Cancellation before committing a copy removes its temporary file; prior task steps may already have completed.

## Browser behavior

Jarvis remembers the last URL it opened. Reading uses a separate ephemeral headless Microsoft Edge context via Playwright, without your signed-in profile or cookies. It extracts visible text and up to eight useful links. Qwen summarizes locally, with the source URL displayed. Search summaries describe visible snippets, not independently verified full articles.

It cannot read a tab you opened yourself unless you supply its public HTTPS URL. Login, consent, CAPTCHA and permission barriers can prevent reading. Jarvis does not bypass them, fill forms, make purchases, send messages or automatically download files. Numbered web results and file results are separate.

## Files, privacy and memory

Explicit-folder searches scan up to 10,000 files. Searches without a folder or mentioning your computer scan common folders and local drive roots, up to 200,000 files or 30 seconds. Only five newest filename matches are retained. A limited scan is not proof a file does not exist.

Supported types include PDF, Office/OpenDocument files, text, Markdown, common images/audio/video, and common source formats. Search matches filenames, not document contents. Executables/installers are not opened. Python/JavaScript/HTML/CSS/JSON/XML open in VS Code rather than executing.

System/AppData/hidden directories, junctions/symlinks, other profiles and common credential names are excluded. This is a path/name policy, not a content classifier. Add sensitive folders to local **privacy_config.json** before broad searches. Its structure is an object with an excluded_paths array of absolute directory paths. See privacy_config.example.json.

The policy is checked again before opening/changing a file. Invalid configuration blocks access rather than ignoring the policy. Local configuration is excluded from Git.

Recent context stays in RAM: six exchanges, file results and selection. That's all or restart clears it. No conversation database is saved. The GUI shows a bounded transcript. New diagnostic logs record action/error information rather than routine speech transcripts; older-version logs may contain transcripts. Logs rotate and are excluded from Git.

## Code drafts

Qwen creates one small standalone file under a new **generated_projects** subfolder. Python drafts receive a syntax check, then open in VS Code. Drafts are **not executed**; syntax validity does not prove correctness or safety. Review before running. Jarvis does not edit existing projects, install code dependencies or run generated shell commands. Generated code is excluded from Git.

## Setup on another Windows PC

Requires Python 3.11, Windows audio/speech support, a microphone, installed Edge for page reading, and Ollama for AI requests. VS Code is needed for code/source opening.

1. Download the repository without .venv, models or logs.
2. Run **setup.bat** once. It creates a virtual environment, installs **requirements-lock.txt**, and downloads Whisper base and Hey Jarvis models. Internet is required for setup.
3. Install/start Ollama and run **setup_model.bat** to download qwen3:1.7b (about 1.4 GB).
4. Run **diagnostics.bat**, then **run.bat**.

No extra Playwright browser download is needed: the reader uses installed Edge. Basic voice commands work offline after setup. Ollama being unavailable does not prevent routine commands.

Copy **settings.example.json** to **settings.json** to adjust microphone_device, speech_threshold, wake_threshold, cpu_threads, followup_seconds or pointer_enabled. Restart after changes. List devices with the sounddevice module. **run.bat --no-mic** provides typed mode without loading speech models or accessing the mic.

Optional Windows sign-in startup is **not enabled**. Run startup.ps1 from PowerShell to enable it; pass -Disable to remove the shortcut. Consider microphone startup behavior before enabling it.

## Verification and troubleshooting

Run the virtual environment's Python with -m unittest -q for tests, app.py --doctor for diagnostics, or -m pip check for dependency consistency.

Tests use temporary fixtures and mock external actions, not personal files. **app.py --text** executes a supplied command; file changes are declined because no GUI approval is present. Use it only when you intend the action.

- Voice unavailable: typed commands remain usable. Use Diagnostics, check the selected microphone and existing Windows permissions, then rerun setup if models are missing.
- Wake misses: use Listen once, then tune thresholds with your actual voice.
- No AI response: start Ollama; check its model list includes qwen3:1.7b. Cancel a slow request.
- Browser read fails: try another public URL. Completing login manually in your browser does not grant Jarvis's isolated reader that login.
- App opening fails: check its standard Windows installation path. Technical errors appear in assistant.log; model setup errors are in model-download.log/model-error.log.

Qwen3 1.7B can misunderstand complex tasks. Unsupported actions are rejected rather than converted into arbitrary shell execution. Planning has a six-tool limit and a three-minute budget checked between calls; individual inference/browser calls have their own timeouts. Real voice accuracy depends on the microphone, room and accent.

## Architecture

app.py owns the voice loop, worker, UI and routing. task_control.py enforces cancellation/confirmation. planner.py and ollama_client.py handle local inference. file_actions.py owns privacy-aware search and result memory; file_changes.py handles confirmed modifications. desktop_tools.py launches apps/searches and drafts code. browser_tools.py reads public pages. speech_output.py uses Windows SAPI. jarvis_pointer.py displays activity. diagnostics.py reports local health.

References: [faster-whisper](https://github.com/SYSTRAN/faster-whisper), [openWakeWord](https://github.com/dscripka/openWakeWord), [Ollama](https://docs.ollama.com/), [Playwright Edge support](https://playwright.dev/python/docs/browsers).
