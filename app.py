"""Jarvis V1: local wake word, local transcription, bounded Windows commands."""

from __future__ import annotations

import argparse
import logging
import os
import queue
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import wave
import webbrowser
from datetime import datetime
from pathlib import Path

import numpy as np
from file_actions import FileSession, permitted


APP_DIR = Path(__file__).resolve().parent
LOG_FILE = APP_DIR / "assistant.log"
SAMPLE_RATE = 16000
FRAME_SAMPLES = 1280  # 80 ms, as recommended by openWakeWord.
WAKE_THRESHOLD = 0.5
FOLLOWUP_SECONDS = 10
FILE_SESSION = FileSession()

logging.basicConfig(
    filename=LOG_FILE,
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
    encoding="utf-8",
)


def normalize(text: str) -> str:
    return re.sub(r"\s+", " ", text.casefold().strip().rstrip(".!?"))


def route_command(text: str) -> tuple[str, str]:
    """Return (action, argument); no arbitrary command execution."""
    original = re.sub(r"\s+", " ", text.strip().rstrip(".!?"))
    text = normalize(text)
    text = re.sub(r"^(hey|hello) jarvis[, ]*", "", text).strip()
    original = re.sub(r"^(?:hey|hello) jarvis[, ]*", "", original, flags=re.IGNORECASE).strip()
    if not text:
        return "unknown", ""
    if text in {"stop", "quit", "exit", "goodbye", "stop listening"}:
        return "quit", ""
    if text in {"that's all", "that is all", "thanks jarvis", "thank you jarvis"}:
        return "done", ""
    if re.fullmatch(r"(?:and )?(what(?:'s| is) the time|tell me the time|current time)", text):
        return "time", ""
    if re.fullmatch(
        r"(?:(?:find|search for|get) (?:the |my )?)?"
        r"(?:newest|latest|most recent) pdfs?"
        r"(?: files?)?(?: (?:in|from|and) (?:my |the )?downloads?)?"
        r" and (?:open|launch) it",
        text,
    ):
        return "open_latest_pdf", "downloads"
    if re.fullmatch(
        r"(?:open|launch) (?:the |my )?"
        r"(?:newest|latest|most recent) pdfs?"
        r"(?: files?)?(?: (?:in|from) (?:my |the )?downloads?)?",
        text,
    ):
        return "open_latest_pdf", "downloads"
    match = re.fullmatch(r"(?:open|launch|start) (?:the )?(notepad|calculator|calc|browser|chrome|edge|vs code|visual studio code)", text)
    if match:
        return "open", match.group(1)
    match = re.fullmatch(r"(?:find|search for|look for) (.+?)(?: (?:in|on) (?:my |the )?(desktop|documents|downloads))?", text)
    if match:
        if re.search(r"\b(?:and|then)\b", text):
            return "unknown", text
        return "find", f"{match.group(1)}|{match.group(2) or 'documents'}"
    match = re.fullmatch(r"(?:type|write|dictate) (.+)", text)
    if match:
        return "type", re.sub(r"^(?:type|write|dictate) ", "", original, flags=re.IGNORECASE)
    return "unknown", text


def find_files(query: str, location: str) -> str:
    home = Path.home()
    roots = {
        "desktop": home / "OneDrive" / "Desktop",
        "documents": home / "Documents",
        "downloads": home / "Downloads",
    }
    root = roots[location]
    if not root.is_dir() and location == "desktop":
        root = home / "Desktop"
    if not root.is_dir() and location == "documents":
        root = home / "OneDrive" / "Documents"
    if not root.is_dir():
        return f"I could not find your {location} folder."
    query = query.casefold()
    matches: list[Path] = []
    scanned = 0
    for base, dirs, files in os.walk(root, followlinks=False):
        dirs[:] = [d for d in dirs if permitted(Path(base)/d)][:100]
        for name in files:
            scanned += 1
            if query in name.casefold() and permitted(Path(base)/name):
                matches.append(Path(base) / name)
                if len(matches) >= 10:
                    break
            if scanned >= 10000:
                break
        if len(matches) >= 10 or scanned >= 10000:
            break
    if not matches:
        return f"I found no files matching {query} in {location}."
    return "Found:\n" + "\n".join(str(path) for path in matches)


def newest_pdf(root: Path) -> Path | None:
    """Find the newest PDF under Downloads, with a bounded scan."""
    newest: Path | None = None
    newest_time = float("-inf")
    scanned = 0
    for base, dirs, files in os.walk(root, followlinks=False):
        dirs[:] = [d for d in dirs if permitted(Path(base)/d)][:100]
        for name in files:
            scanned += 1
            if name.casefold().endswith(".pdf"):
                candidate = Path(base) / name
                try:
                    if not permitted(candidate) or not candidate.is_file():
                        continue
                    modified = candidate.stat().st_mtime
                except OSError:
                    continue
                if modified > newest_time:
                    newest, newest_time = candidate, modified
            if scanned >= 10000:
                break
        if scanned >= 10000:
            break
    return newest


def execute(action: str, argument: str) -> str:
    if action in {'web_search','website','draft_code','window'}:
        from desktop_tools import dispatch
        return dispatch(action, argument)
    if action == "time":
        return "The time is " + datetime.now().strftime("%I:%M %p").lstrip("0") + "."
    if action == "find":
        query, location = argument.rsplit("|", 1)
        return find_files(query, location)
    if action == "open_latest_pdf":
        downloads = Path.home() / "Downloads"
        if not downloads.is_dir():
            return "I could not find your Downloads folder."
        target = newest_pdf(downloads)
        if target is None:
            return "I could not find a PDF in Downloads."
        try:
            os.startfile(str(target))
        except OSError as exc:
            logging.exception("Could not open PDF: %s", target)
            return f"I found {target.name}, but Windows could not open it: {exc}"
        return f"Opening the newest PDF: {target.name}\n{target}"
    if action == "open":
        if argument == "notepad":
            subprocess.Popen(["notepad.exe"])
            return "Opening Notepad."
        if argument in {"calculator", "calc"}:
            subprocess.Popen(["calc.exe"])
            return "Opening Calculator."
        if argument in {'chrome','edge','vs code','visual studio code'}:
            from desktop_tools import launch_app
            return launch_app('vs code' if argument == 'visual studio code' else argument)
        if argument in {"browser", "chrome", "edge"}:
            if argument == "browser":
                webbrowser.open("about:blank")
            else:
                exe = shutil.which("chrome.exe" if argument == "chrome" else "msedge.exe")
                if not exe:
                    return f"I could not find {argument}. Try saying open browser."
                subprocess.Popen([exe])
            return f"Opening {argument}."
        if argument in {"vs code", "visual studio code"}:
            exe = shutil.which("code.cmd") or shutil.which("code.exe")
            if not exe:
                return "I could not find VS Code on PATH. Add its command to PATH first."
            subprocess.Popen([exe], shell=False)
            return "Opening VS Code."
    if action == "type":
        import pyautogui

        if not argument.isascii():
            return "Version 1 can type ASCII text only."
        # The terminal remains focused unless the user selects a target window.
        title = (pyautogui.getActiveWindowTitle() or "").casefold()
        if any(blocked in title for blocked in ("terminal", "powershell", "jarvis v1", "command prompt")):
            return "Select the window where I should type, then repeat the command."
        pyautogui.write(argument, interval=0.01)
        return "Typed the text into the active window."
    if action == "quit":
        return "Stopping Jarvis."
    if action == "done":
        return "Okay. Say Hey Jarvis when you need me."
    return "I do not know that command yet. See the supported commands in README.md."


def save_wav(samples: np.ndarray) -> Path:
    file = tempfile.NamedTemporaryFile(suffix=".wav", delete=False)
    path = Path(file.name)
    with file:
        with wave.open(file, "wb") as wav:
            wav.setnchannels(1)
            wav.setsampwidth(2)
            wav.setframerate(SAMPLE_RATE)
            wav.writeframes(samples.astype(np.int16).tobytes())
    return path


def handle_request(text: str, status=print) -> str:
    result = _handle_request(text, status)
    if route_command(text)[0] in {'done', 'quit'}:
        FILE_SESSION.clear()
    else:
        FILE_SESSION.remember(text, result)
    return result


def _handle_request(text: str, status) -> str:
    from desktop_tools import parse_desktop, dispatch
    desktop = parse_desktop(text)
    if desktop:
        status('Working: ' + desktop[0])
        try:
            return dispatch(*desktop)
        except Exception as exc:
            logging.exception('Desktop action failed')
            return f'I could not complete that action: {exc}'
    file_result = FILE_SESSION.handle(text)
    if file_result is not None:
        return file_result
    action, argument = route_command(text)
    if action == 'find':
        query, folder = argument.rsplit('|', 1)
        query = re.sub(r'^(?:my|the) ', '', query)
        if not re.search(r'\b(?:desktop|documents|downloads)\b', text, re.I):
            folder = 'system'
        query = re.sub(r' (?:in|on) (?:my |the )?(?:system|computer|pc|all drives)$', '', query, flags=re.I)
        result = FILE_SESSION.search(query, folder)
        if not result['files']:
            return 'No matching documents found.'
        return 'Found:\n' + '\n'.join(f"{f['id']}. {f['name']}" for f in result['files'])
    if action != "unknown":
        return execute(action, argument)
    status("Thinking with Qwen locally...")
    try:
        from planner import run_tools
        return run_tools(text, FILE_SESSION, execute, status)
    except ValueError:
        logging.exception("Local planner proposed an invalid action")
        return "I could not turn that request into a supported action. Please rephrase or name the file and folder."
    except Exception:
        logging.exception("Local planner failed")
        return "The local planner is unavailable. Check Ollama is running with qwen3:1.7b installed. Basic commands still work."


def record_command(audio_queue: queue.Queue[np.ndarray], status, max_seconds: int = 8) -> np.ndarray:
    """Record until speech ends or the listening window expires."""
    status("Listening for another command..." if max_seconds == FOLLOWUP_SECONDS else "Listening for command...")
    chunks: list[np.ndarray] = []
    heard_speech = False
    speech_frames = 0
    quiet_frames = 0
    for _ in range(int(max_seconds * SAMPLE_RATE / FRAME_SAMPLES)):
        try:
            frame = audio_queue.get(timeout=1.0)
        except queue.Empty:
            break
        chunks.append(frame)
        rms = float(np.sqrt(np.mean(frame.astype(np.float32) ** 2)))
        if rms > 350:
            speech_frames += 1
            if speech_frames >= 3:
                heard_speech = True
            quiet_frames = 0
        elif heard_speech:
            quiet_frames += 1
        if heard_speech and quiet_frames >= 12:
            break
    return np.concatenate(chunks) if heard_speech else np.empty(0, dtype=np.int16)


def voice_loop(status, stop_event: threading.Event, no_wake: bool = False) -> None:
    try:
        import sounddevice as sd
        from faster_whisper import WhisperModel
        from speech_output import speak

        status("Loading local speech model...")
        speech_model = WhisperModel("base", device="cpu", compute_type="int8", cpu_threads=4)
        wake_model = None
        if not no_wake:
            status("Loading Hey Jarvis detector...")
            import openwakeword
            from openwakeword.model import Model

            openwakeword.utils.download_models(["hey_jarvis"])
            wake_model = Model(wakeword_models=["hey_jarvis"], inference_framework="onnx")
        audio_queue: queue.Queue[np.ndarray] = queue.Queue(maxsize=200)

        def callback(indata, frames, timestamp, callback_status):
            if callback_status:
                logging.warning("Audio status: %s", callback_status)
            try:
                audio_queue.put_nowait(indata[:, 0].copy())
            except queue.Full:
                pass

        with sd.InputStream(samplerate=SAMPLE_RATE, channels=1, dtype="int16", blocksize=FRAME_SAMPLES, callback=callback):
            status("Ready. Say 'Hey Jarvis'." if wake_model else "Ready. Recording one command.")
            followup = False
            while not stop_event.is_set():
                if wake_model and not followup:
                    try:
                        frame = audio_queue.get(timeout=0.3)
                    except queue.Empty:
                        continue
                    scores = wake_model.predict(frame)
                    if max(scores.values(), default=0) < WAKE_THRESHOLD:
                        continue
                    wake_model.reset()
                    status("Wake word detected. Speak after the beep.")
                    import winsound
                    winsound.Beep(880, 120)
                    time.sleep(0.35)  # Keep the beep and its echo out of the command.
                    while not audio_queue.empty():
                        audio_queue.get_nowait()
                samples = record_command(audio_queue, status, FOLLOWUP_SECONDS if followup else 8)
                if samples.size < SAMPLE_RATE // 3:
                    followup = False
                    status("Ready. Say 'Hey Jarvis'.")
                    continue
                path = save_wav(samples)
                try:
                    status("Transcribing...")
                    segments, _ = speech_model.transcribe(str(path), beam_size=3, vad_filter=False)
                    transcript = " ".join(s.text.strip() for s in segments).strip()
                finally:
                    path.unlink(missing_ok=True)
                if not transcript:
                    followup = False
                    status("I did not catch that. Say 'Hey Jarvis' to try again.")
                    continue
                action, argument = route_command(transcript)
                status("Heard: " + transcript)
                logging.info("Transcript=%r action=%s", transcript, action)
                result = handle_request(transcript, status)
                status(result)
                try:
                    speak(result)
                except Exception:
                    logging.exception("Speech output failed")
                if action == "quit" or no_wake:
                    stop_event.set()
                else:
                    while not audio_queue.empty():
                        audio_queue.get_nowait()
                    followup = action != "done"
                    status(result + (f"\n\nYou can say another command now ({FOLLOWUP_SECONDS} seconds)." if followup else "\n\nReady. Say 'Hey Jarvis'."))
    except Exception as exc:
        logging.exception("Assistant failed")
        status(f"Error: {exc}. See assistant.log.")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--once", action="store_true", help="Record one command without wake word")
    parser.add_argument("--text", help="Run a text command without microphone, for testing")
    args = parser.parse_args()
    if args.text is not None:
        action, argument = route_command(args.text)
        print(f"Action: {action}; argument: {argument}")
        print(handle_request(args.text))
        return
    import tkinter as tk

    root = tk.Tk()
    root.title("Jarvis V1")
    root.geometry("560x220")
    root.configure(bg="#102a43")
    label = tk.Label(root, text="Starting...", bg="#102a43", fg="white", font=("Segoe UI", 12), wraplength=510, justify="left")
    label.pack(padx=22, pady=25, anchor="w")
    hint = tk.Label(root, text="Say 'Hey Jarvis', wait for the beep, then speak. Close this window to stop.", bg="#102a43", fg="#9fb3c8", wraplength=510, justify="left")
    hint.pack(padx=22, anchor="w")
    messages: queue.Queue[str] = queue.Queue()
    stop_event = threading.Event()

    def status(message: str) -> None:
        messages.put(message)
        print(message, flush=True)

    def poll() -> None:
        while not messages.empty():
            label.config(text=messages.get_nowait())
        if stop_event.is_set():
            root.after(1000, root.destroy)
        else:
            root.after(100, poll)

    def close() -> None:
        stop_event.set()
        root.destroy()

    root.protocol("WM_DELETE_WINDOW", close)
    worker = threading.Thread(target=voice_loop, args=(status, stop_event, args.once), daemon=True)
    worker.start()
    poll()
    root.mainloop()


if __name__ == "__main__":
    main()
