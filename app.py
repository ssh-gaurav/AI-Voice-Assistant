"""Jarvis V1: local wake word, local transcription, bounded Windows commands."""

from __future__ import annotations

import argparse
import logging
from logging.handlers import RotatingFileHandler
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
from task_control import TaskControl, CURRENT, Cancelled, checkpoint
from settings import load_settings


APP_DIR = Path(__file__).resolve().parent
LOG_FILE = APP_DIR / "assistant.log"
SAMPLE_RATE = 16000
FRAME_SAMPLES = 1280  # 80 ms, as recommended by openWakeWord.
WAKE_THRESHOLD = 0.5
FOLLOWUP_SECONDS = 10
FILE_SESSION = FileSession()
SETTINGS = load_settings()
FOLLOWUP_SECONDS = SETTINGS['followup_seconds']

logging.basicConfig(
    handlers=[RotatingFileHandler(LOG_FILE,maxBytes=1_000_000,backupCount=2,encoding='utf-8')],
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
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
    if text in {'hello','hi','hey jarvis'}:
        return 'greeting',''
    if text in {'help','what can you do','show commands'}:
        return 'help',''
    if text in {"what is today's date", "what's today's date",'today date','tell me the date'}:
        return 'date',''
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
    checkpoint()
    if action == 'greeting':
        return 'Hello. Tell me what you want to do, or say help for examples.'
    if action == 'help':
        return 'Try: search Google for a topic; find my resume; open that one; write a Python program; summarize this page; maximize Notepad. File changes need approval. Use Cancel task or Ctrl+Alt+Backspace to stop.'
    if action == 'date':
        return datetime.now().strftime('Today is %A, %d %B %Y.')
    if action == 'file_change':
        from file_changes import change_file
        return change_file(argument,FILE_SESSION)
    if action in {'web_search','website','draft_code','window','named_browser_search','web_read','web_results','web_result','research'}:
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
    checkpoint()
    result = _handle_request(text, status)
    if route_command(text)[0] in {'done', 'quit'}:
        FILE_SESSION.clear()
        from browser_tools import clear
        clear()
    else:
        FILE_SESSION.remember(text, result)
    return result


def _handle_request(text: str, status) -> str:
    # File changes always require a concrete preview, never a spoken "yes".
    import json
    clean = normalize(text)
    change = re.fullmatch(r'create (?:a )?folder (.+)', text.strip(), re.I)
    if change:
        return execute('file_change',json.dumps({'operation':'mkdir','destination':change.group(1)}))
    change = re.fullmatch(r'(copy|move|rename) (?:it|that file|the selected file|selected file) to (.+)', text.strip(), re.I)
    if change:
        operation,destination = change.groups()
        if operation.casefold() == 'rename' and FILE_SESSION.selected is not None:
            destination = str(FILE_SESSION.results[FILE_SESSION.selected].parent/destination)
        return execute('file_change',json.dumps({'operation':operation.casefold(),'source':'selected','destination':destination}))
    from desktop_tools import parse_desktop, dispatch
    desktop = parse_desktop(text)
    if desktop:
        status('Working: ' + desktop[0])
        try:
            return dispatch(*desktop)
        except Cancelled:
            raise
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
    except Cancelled:
        raise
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
    speech_started = None
    for frame_number in range(int((max_seconds+12) * SAMPLE_RATE / FRAME_SAMPLES)):
        checkpoint()
        try:
            frame = audio_queue.get(timeout=1.0)
        except queue.Empty:
            break
        chunks.append(frame)
        rms = float(np.sqrt(np.mean(frame.astype(np.float32) ** 2)))
        if rms > SETTINGS['speech_threshold']:
            speech_frames += 1
            if speech_frames >= 3:
                heard_speech = True
                if speech_started is None:
                    speech_started = frame_number
            quiet_frames = 0
        elif heard_speech:
            quiet_frames += 1
        else:
            speech_frames = 0
        if not heard_speech and frame_number >= int(max_seconds*SAMPLE_RATE/FRAME_SAMPLES)-1:
            break
        if speech_started is not None and frame_number-speech_started >= int(12*SAMPLE_RATE/FRAME_SAMPLES):
            break
        if heard_speech and quiet_frames >= 12:
            break
    return np.concatenate(chunks) if heard_speech else np.empty(0, dtype=np.int16)



def voice_loop(status, stop_event: threading.Event, no_wake=False, control=None, no_mic=False):
    control = control or TaskControl()
    token = CURRENT.set(control)
    stream = None
    speech_model = wake_model = None
    audio_queue = queue.Queue(maxsize=150)
    followup = False
    try:
        if not no_mic:
            try:
                import sounddevice as sd
                from faster_whisper import WhisperModel
                from openwakeword.model import Model
                status('Loading cached speech and wake models...')
                speech_model = WhisperModel('base', device='cpu', compute_type='int8',
                                           cpu_threads=SETTINGS['cpu_threads'], local_files_only=True)
                if not no_wake:
                    wake_model = Model(wakeword_models=['hey_jarvis'],inference_framework='onnx')
                def callback(indata, frames, timestamp, callback_status):
                    if control.paused.is_set():
                        return
                    try:
                        audio_queue.put_nowait(indata[:,0].copy())
                    except queue.Full:
                        pass
                stream=sd.InputStream(samplerate=SAMPLE_RATE,channels=1,dtype='int16',
                                      blocksize=FRAME_SAMPLES,device=SETTINGS['microphone_device'],callback=callback)
                stream.start()
            except Exception as exc:
                logging.exception('Voice initialization failed')
                if stream:
                    stream.close()
                stream=None
                status(f'Voice unavailable: {exc}. Typed commands still work. Run setup.bat or Diagnostics.')
        status("Ready. Say 'Hey Jarvis' or type a command." if stream else 'Ready. Type a command; microphone is unavailable or disabled.')
        while not stop_event.is_set():
            if control.cancelled.is_set():
                control.cancelled.clear()
                followup=False
                while not audio_queue.empty():
                    audio_queue.get_nowait()
                status("Task cancelled. Ready. Say 'Hey Jarvis' or type a command.")
            if stream:
                try:
                    if control.paused.is_set() and stream.active:
                        stream.stop()
                        status('Microphone paused. Typed commands still work.')
                    elif not control.paused.is_set() and not stream.active:
                        stream.start()
                        status("Ready. Say 'Hey Jarvis'.")
                except Exception as exc:
                    stream.close()
                    stream=None
                    status(f'Voice unavailable: {exc}. Typed commands still work.')
            try:
                transcript=control.commands.get_nowait()
            except queue.Empty:
                transcript=None
            if transcript is None and (not stream or control.paused.is_set()):
                stop_event.wait(.1)
                continue
            try:
                if transcript is None:
                    manual=control.listen_once.is_set()
                    if manual:
                        control.listen_once.clear()
                    if wake_model and not followup and not manual:
                        try:
                            frame=audio_queue.get(timeout=.2)
                        except queue.Empty:
                            continue
                        scores=wake_model.predict(frame)
                        if max(scores.values(),default=0)<SETTINGS['wake_threshold']:
                            continue
                        wake_model.reset()
                    if not followup:
                        status('Wake word detected. Speak after the beep.')
                        import winsound
                        winsound.Beep(880,120)
                        stop_event.wait(.35)
                        while not audio_queue.empty():
                            audio_queue.get_nowait()
                    control.active.set()
                    samples=record_command(audio_queue,status,FOLLOWUP_SECONDS if followup else 8)
                    if samples.size < SAMPLE_RATE//3:
                        followup=False
                        status("Ready. Say 'Hey Jarvis'.")
                        continue
                    path=save_wav(samples)
                    try:
                        status('Transcribing...')
                        segments,_=speech_model.transcribe(str(path),beam_size=3,vad_filter=False)
                        transcript=' '.join(segment.text.strip() for segment in segments).strip()
                    finally:
                        path.unlink(missing_ok=True)
                    checkpoint()
                    if not transcript:
                        followup=False
                        status("I did not catch that. Ready. Say 'Hey Jarvis'.")
                        continue
                control.active.set()
                status('Heard: '+transcript)
                action,_=route_command(transcript)
                logging.info('Command routed: %s',action)
                result=handle_request(transcript,status)
                checkpoint()
                status(result)
                from speech_output import speak
                try:
                    status('Speaking...')
                    speak(result,control.cancelled)
                except Exception:
                    logging.exception('Speech failed')
                checkpoint()
                if action=='quit' or no_wake:
                    stop_event.set()
                else:
                    followup=action!='done'
                    status(result+(f'\n\nYou can say another command now ({FOLLOWUP_SECONDS} seconds).' if followup and stream and not control.paused.is_set() else "\n\nReady. Say 'Hey Jarvis' or type a command."))
            except Cancelled:
                followup=False
                status('Task cancelled. Completed actions are not undone.')
            except Exception as exc:
                followup=False
                logging.exception('Request failed')
                status(f'Action failed: {exc}. You can try another command.')
            finally:
                control.active.clear()
                while not audio_queue.empty():
                    audio_queue.get_nowait()
    finally:
        if stream:
            stream.close()
        CURRENT.reset(token)


def main():
    if sys.stdout and hasattr(sys.stdout,'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8',errors='replace')
    parser=argparse.ArgumentParser(description='Jarvis local Windows voice assistant')
    parser.add_argument('--once',action='store_true')
    parser.add_argument('--text',help='Execute one text command; UI confirmations are declined')
    parser.add_argument('--no-mic',action='store_true',help='Typed-command mode without microphone/models')
    parser.add_argument('--doctor',action='store_true',help='Print diagnostics without listening')
    args=parser.parse_args()
    if args.doctor:
        from diagnostics import report
        print(report())
        return
    if args.text is not None:
        try:
            print(handle_request(args.text))
        except Exception as exc:
            print(f'Action failed: {exc}')
            raise SystemExit(1)
        return
    import tkinter as tk
    from tkinter import scrolledtext
    import win32api
    import win32event
    mutex=win32event.CreateMutex(None,False,'Local\\JarvisVoiceAssistantDesktop')
    if win32api.GetLastError()==183:
        import ctypes
        ctypes.windll.user32.MessageBoxW(0,'Jarvis is already running. Open its existing window.','Jarvis',64)
        return
    root=tk.Tk()
    root.title('Jarvis V1')
    root.geometry('780x660')
    root.minsize(640,540)
    root.configure(bg='#102a43')
    control=TaskControl()
    stop_event=threading.Event()
    messages=queue.Queue()
    pointer=None
    if SETTINGS['pointer_enabled']:
        try:
            from jarvis_pointer import JarvisPointer
            pointer=JarvisPointer(root)
        except Exception:
            logging.exception('Pointer unavailable')
    state=tk.Label(root,text='Starting...',bg='#102a43',fg='#9fddeb',font=('Segoe UI',12),wraplength=740,justify='left')
    state.pack(fill='x',padx=16,pady=12)
    history=scrolledtext.ScrolledText(root,wrap='word',font=('Segoe UI',10),height=15,state='disabled',bg='#173b56',fg='white')
    history.pack(fill='both',expand=True,padx=16)
    def append(message):
        history.configure(state='normal')
        history.insert('end',message+'\n\n')
        # Bound the visible session history as well as planner memory.
        if int(history.index('end-1c').split('.')[0])>300:
            history.delete('1.0','60.0')
        history.see('end')
        history.configure(state='disabled')
    confirm_frame=tk.Frame(root,bg='#314e64')
    preview=tk.Text(confirm_frame,height=5,wrap='word',font=('Segoe UI',9))
    preview.pack(fill='x')
    pending=[None]
    def approve(value):
        if pending[0]:
            pending[0]['approved']=value
            pending[0]['ready'].set()
            pending[0]=None
        confirm_frame.pack_forget()
    tk.Button(confirm_frame,text='Approve exact file change',command=lambda:approve(True)).pack(side='left',padx=5,pady=5)
    tk.Button(confirm_frame,text='Reject',command=lambda:approve(False)).pack(side='left',padx=5,pady=5)
    entry=tk.Entry(root,font=('Segoe UI',12))
    entry.pack(fill='x',padx=16,pady=10)
    entry.focus_set()
    def status(message):
        messages.put(str(message))
        print(message,flush=True)
    def submit(event=None):
        text=entry.get().strip()
        if not text:
            return
        if control.active.is_set() or not control.commands.empty():
            status('Wait for the current task or press Cancel task.')
            return
        entry.delete(0,'end')
        control.commands.put_nowait(text)
    entry.bind('<Return>',submit)
    controls=tk.Frame(root,bg='#102a43')
    controls.pack(fill='x',padx=16,pady=5)
    def cancel():
        control.cancelled.set()
        approve(False)
        state.config(text='Cancelling task...')
    def pause():
        if control.paused.is_set():
            control.paused.clear()
            pause_button.config(text='Pause mic')
        else:
            control.paused.set()
            cancel()
            pause_button.config(text='Resume mic')
    def listen():
        if control.active.is_set():
            return
        control.paused.clear()
        pause_button.config(text='Pause mic')
        control.listen_once.set()
    tk.Button(controls,text='Send command',command=submit).pack(side='left',padx=3)
    tk.Button(controls,text='Listen once',command=listen).pack(side='left',padx=3)
    pause_button=tk.Button(controls,text='Pause mic',command=pause)
    pause_button.pack(side='left',padx=3)
    tk.Button(controls,text='Cancel task',command=cancel,bg='#f5b7b1').pack(side='left',padx=3)
    def diagnostics():
        def check():
            from diagnostics import report
            status(report())
        threading.Thread(target=check,daemon=True).start()
    tk.Button(controls,text='Diagnostics',command=diagnostics).pack(side='left',padx=3)
    tk.Label(root,text='Say Hey Jarvis, wait for the beep, then speak. Ctrl+Alt+Backspace cancels a task.\nFile changes require the on-screen approval button. Close this window to stop.',bg='#102a43',fg='#9fb3c8',wraplength=740,justify='left').pack(fill='x',padx=16,pady=8)
    previous=['']
    def poll():
        from jarvis_pointer import phase_for_status
        import ctypes
        keys=ctypes.windll.user32.GetAsyncKeyState
        if all(keys(k)&0x8000 for k in (0x11,0x12,0x08)):
            cancel()
        while not messages.empty():
            message=messages.get_nowait()
            state.config(text=message[:250])
            if pointer:
                pointer.set_phase(phase_for_status(message))
            if message!=previous[0] and not message.startswith(('Listening','Speaking','Ready.','Transcribing','Loading','Thinking','Action:')):
                append(message)
            previous[0]=message
        if pending[0] and pending[0]['ready'].is_set():
            approve(False)
        if pending[0] is None and not control.confirmations.empty():
            item=control.confirmations.get_nowait()
            if not item['ready'].is_set() and not control.cancelled.is_set():
                pending[0]=item
                preview.delete('1.0','end')
                preview.insert('1.0',item['preview'])
                confirm_frame.pack(fill='x',padx=16,pady=5,before=entry)
        if stop_event.is_set():
            root.after(1000,close)
        else:
            root.after(100,poll)
    def close():
        stop_event.set()
        control.cancelled.set()
        approve(False)
        if pointer:
            pointer.close()
        root.destroy()
        win32api.CloseHandle(mutex)
    root.protocol('WM_DELETE_WINDOW',close)
    root.bind('<Escape>',lambda event:cancel())
    threading.Thread(target=voice_loop,args=(status,stop_event,args.once,control,args.no_mic),daemon=True).start()
    poll()
    root.mainloop()


if __name__=='__main__':
    main()
