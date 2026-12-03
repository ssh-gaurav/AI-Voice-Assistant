"""A click-through Jarvis activity pointer, controlled by Tk's UI thread."""
import ctypes
import tkinter as tk

COLORS = {'listening':'#FBBF24', 'thinking':'#38BDF8', 'acting':'#34D399', 'speaking':'#C084FC'}


def phase_for_status(message):
    lower = message.lower()
    if lower.startswith(('ready.', 'error:', 'i did not catch', 'loading', 'starting', 'task cancelled', 'action failed', 'microphone paused', 'voice unavailable')) or '\n\nready.' in lower:
        return 'idle'
    if lower.startswith(('listening', 'wake phrase', 'wake word')) or 'another command now' in lower:
        return 'listening'
    if lower.startswith(('transcribing', 'thinking')):
        return 'thinking'
    if lower.startswith('speaking'):
        return 'speaking'
    return 'acting'


class JarvisPointer:
    def __init__(self, root):
        self.root = root
        self.phase = 'idle'
        self.closed = False
        self.window = tk.Toplevel(root)
        self.window.withdraw()
        self.window.overrideredirect(True)
        self.window.attributes('-topmost', True)
        self.window.configure(bg='#010203')
        self.window.attributes('-transparentcolor', '#010203')
        self.canvas = tk.Canvas(self.window, width=78, height=78, bg='#010203', highlightthickness=0)
        self.canvas.pack()
        self.ring = self.canvas.create_oval(5,5,65,65,outline='#38BDF8',width=3)
        self.canvas.create_polygon(26,17,26,47,34,39,41,51,47,47,39,35,51,34,
                                   fill='white',outline='#102a43')
        self.label = self.canvas.create_text(39,73,text='',fill='#38BDF8',font=('Segoe UI',7))
        self.window.update_idletasks()
        self._click_through()
        self.root.after(40,self.tick)

    def _click_through(self):
        import win32gui
        import win32con
        hwnd = win32gui.GetParent(self.window.winfo_id()) or self.window.winfo_id()
        flags = win32gui.GetWindowLong(hwnd, win32con.GWL_EXSTYLE)
        win32gui.SetWindowLong(hwnd, win32con.GWL_EXSTYLE,
                              flags | 0x20 | 0x80000 | 0x08000000 | 0x80)

    def set_phase(self, phase):
        self.phase = phase
        if phase == 'idle':
            self.window.withdraw()
        else:
            color = COLORS.get(phase, COLORS['acting'])
            self.canvas.itemconfig(self.ring,outline=color)
            self.canvas.itemconfig(self.label,text=phase,fill=color)
            self.window.deiconify()
            self._click_through()

    def tick(self):
        if self.closed:
            return
        if self.phase != 'idle':
            import win32api
            x,y = win32api.GetCursorPos()
            x = min(max(0,x+18),self.root.winfo_screenwidth()-80)
            y = min(max(0,y+18),self.root.winfo_screenheight()-80)
            self.window.geometry(f'78x82+{x}+{y}')
        self.root.after(40,self.tick)

    def close(self):
        self.closed = True
        self.window.destroy()
