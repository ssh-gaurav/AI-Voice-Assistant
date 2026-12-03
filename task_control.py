"""Task cancellation and explicit confirmation shared by UI and command worker."""
import contextvars
import queue
import threading
import time


class Cancelled(Exception):
    pass


class TaskControl:
    def __init__(self):
        self.cancelled = threading.Event()
        self.paused = threading.Event()
        self.listen_once = threading.Event()
        self.commands = queue.Queue(maxsize=1)
        self.confirmations = queue.Queue()
        self.active = threading.Event()

    def check(self):
        if self.cancelled.is_set():
            raise Cancelled('Task cancelled.')

    def confirm(self, preview):
        self.check()
        response = {'preview': preview, 'ready': threading.Event(), 'approved': False}
        self.confirmations.put(response)
        deadline = time.monotonic()+60
        while not response['ready'].wait(.1):
            self.check()
            if time.monotonic() > deadline:
                response['ready'].set()
                return False
        self.check()
        return response['approved']


CURRENT = contextvars.ContextVar('jarvis_task', default=None)


def checkpoint():
    task = CURRENT.get()
    if task:
        task.check()


def confirm(preview):
    task = CURRENT.get()
    return task.confirm(preview) if task else False


def wait_for_request(call):
    """Cancel waiting for inference; its late result cannot execute a tool."""
    task = CURRENT.get()
    if task is None:
        return call()
    output = queue.Queue(maxsize=1)
    def worker():
        try:
            output.put((True, call()))
        except Exception as exc:
            output.put((False, exc))
    threading.Thread(target=worker, daemon=True).start()
    while True:
        task.check()
        try:
            success, result = output.get(timeout=.1)
        except queue.Empty:
            continue
        if success:
            return result
        raise result
