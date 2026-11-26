#!/usr/bin/env python3
"""Aufgaben-Löser – Overlay für Windows.

- Kein Fenster, kein Hintergrund: nur der Text und ein kleines „H“.
- Liegt immer über allen Fenstern; Klicks auf den leeren Bereich gehen durch.
- Das Feld ist immer genau so groß wie der Text.

Bedienung:
  Klick auf „H“        Feld aktivieren (dann Strg+V, Enter)
  „H“ ziehen           verschieben
  Rechtsklick auf „H“  Menü (Einstellungen, Leeren, Updates, Beenden)
  Enter                abschicken      Shift+Enter  neue Zeile
  Esc                  Feld leeren
  Globale Hotkeys (einstellbar): direkt schreiben, Screenshot um die Maus, abschicken,
  ein-/ausblenden, Einstellungen, Feld zur Maus.
"""

import ctypes
import ctypes.wintypes
import io
import os
import sys
import threading
import tkinter as tk
import tkinter.font as tkfont

APP_DIR = os.path.dirname(os.path.abspath(__file__))
if APP_DIR not in sys.path:
    sys.path.insert(0, APP_DIR)

import core  # noqa: E402
import settings_ui  # noqa: E402
from core import (api_key_for, AnswerError, camo_color, hex_rgb, load_config,  # noqa: E402
                  stream_answer, strip_prompt, text_with_image_tag)

try:
    from PIL import ImageGrab, ImageTk
except ImportError:
    ImageGrab = None
    ImageTk = None

KEY_COLOR = "#010203"  # wird von Windows durchsichtig gemacht
DEFAULT_POS = (80, 40)

# ---------------------------------------------------------------- Hotkeys (Windows)
MODS = {"alt": 0x1, "ctrl": 0x2, "shift": 0x4, "win": 0x8, "cmd": 0x8}
KEYS = {"return": 0x0D, "enter": 0x0D, "space": 0x20, "tab": 0x09, "escape": 0x1B, "esc": 0x1B,
        "backspace": 0x08, "delete": 0x2E, "insert": 0x2D, "home": 0x24, "end": 0x23,
        "prior": 0x21, "next": 0x22, "left": 0x25, "up": 0x26, "right": 0x27, "down": 0x28,
        "print": 0x2C, "pause": 0x13}


def parse_hotkey(text):
    """'ctrl+alt+h' -> (modifier-Maske, Virtual-Key) oder None."""
    sp = core.split_hotkey(text)
    if not sp:
        return None
    mods_set, key = sp
    mods = 0
    for m in mods_set:
        mods |= MODS[m]
    if key in KEYS:
        return mods, KEYS[key]
    if len(key) == 1 and key.isascii() and key.isalnum():
        return mods, ord(key.upper())
    if key[0] == "f" and key[1:].isdigit():
        return mods, 0x70 + int(key[1:]) - 1
    ch = core.key_char(key)
    if ch is None:
        return None
    r = ctypes.windll.user32.VkKeyScanW(ord(ch))
    if r == -1:
        return None
    if r & 0x100:
        mods |= MODS["shift"]
    if r & 0x200:
        mods |= MODS["ctrl"]
    if r & 0x400:
        mods |= MODS["alt"]
    return mods, r & 0xFF


# ---------------------------------------------------------------- Overlay
class Overlay:
    def __init__(self, root):
        self.root = root
        self.cfg = load_config()
        self.busy = False
        self.showing_answer = False
        self.last_input = ""
        self._drag = (0, 0)
        self._first_chunk = True
        self.image = None  # wartender Screenshot (PNG-Bytes)
        self._hk_tid = None
        self.auto_fg = None  # automatisch gewählte Textfarbe

        root.overrideredirect(True)
        root.attributes("-topmost", True)
        root.configure(bg=KEY_COLOR)
        root.attributes("-transparentcolor", KEY_COLOR)
        x = int(self.cfg.get("overlay_x", 80))
        y = int(self.cfg.get("overlay_y", 40))
        root.geometry(f"+{x}+{y}")

        self.handle = tk.Label(root, text="H", bd=0, padx=0, pady=0, bg=KEY_COLOR, fg="#000000",
                               font=("Segoe UI", 10, "bold"), cursor="fleur")
        self.handle.grid(row=0, column=0, sticky="nw")
        self.handle.bind("<Button-1>", self.on_handle_down)
        self.handle.bind("<B1-Motion>", self.on_handle_move)
        self.handle.bind("<ButtonRelease-1>", lambda e: (self.remember_position(), self.focus()))
        self.handle.bind("<Button-3>", self.popup_menu)

        self.text = tk.Text(root, wrap="word", undo=True, bd=0, highlightthickness=0, padx=2, pady=0,
                            width=1, height=1, bg=KEY_COLOR, relief="flat", exportselection=False,
                            selectbackground="#9bbcf0", selectforeground="#000000")
        self.text.grid(row=0, column=1, sticky="nw")
        self.text.bind("<Return>", self.on_enter)
        self.text.bind("<Shift-Return>", lambda e: None)
        self.text.bind("<Escape>", lambda e: self.clear())
        self.text.bind("<<Paste>>", self.on_paste)
        self.text.bind("<Control-v>", self.on_paste)
        self.text.bind("<Control-V>", self.on_paste)
        self.text.bind("<KeyRelease>", lambda e: self.after_edit())
        self.text.bind("<Button-3>", self.popup_menu)
        self.text.bind("<Button-1>", lambda e: self.focus(), add="+")

        self.thumb = tk.Label(root, bd=0, bg=KEY_COLOR, compound="top", font=("Segoe UI", 8))
        self.thumb.grid(row=1, column=1, sticky="nw")
        self.thumb.grid_remove()
        self.thumb_img = None

        self.menu = tk.Menu(root, tearoff=0)
        self.menu.add_command(label="Einstellungen…", command=self.open_settings)
        self.menu.add_command(label="Leeren", command=self.clear)
        self.menu.add_command(label="Position zurücksetzen", command=self.reset_position)
        self.menu.add_command(label="Ausblenden", command=self.toggle_visible)
        self.menu.add_command(label="Letzte Eingabe zurück", command=self.restore_input)
        self.menu.add_command(label="Nach Updates suchen", command=self.check_updates)
        self.menu.add_separator()
        self.menu.add_command(label="Beenden", command=self.quit)

        self.apply_style()
        self.fit()
        self.keep_on_top()
        self.start_hotkey()
        self.root.after(1000, self.sample_background)

        if not self.api_key():
            self.set_text("Rechtsklick auf H → Einstellungen → Key eintragen")

    # ----- Darstellung
    def apply_style(self):
        c = self.cfg
        size = max(3, int(c.get("font_size", 9)))
        fg = c.get("fg", "#000000")
        if self.showing_answer:
            asz = int(c.get("answer_font_size", 0) or 0)
            size = max(3, asz if asz > 0 else size - 1)
            fg = c.get("answer_fg") or fg
        handle_color = c.get("handle_color", "#000000")
        if c.get("auto_color"):
            bg = c.get("text_bg")
            auto = self._camo(hex_rgb(bg)) if bg else self.auto_fg
            if auto:
                fg = handle_color = auto
        self.font = tkfont.Font(family=c.get("font_family", "Segoe UI"), size=size,
                                weight="bold" if c.get("bold") else "normal",
                                slant="italic" if c.get("italic") else "roman")
        self.text.configure(font=self.font, fg=fg, insertbackground=fg, bg=c.get("text_bg") or KEY_COLOR)
        self.handle.configure(fg=handle_color,
                              font=("Segoe UI", max(6, int(c.get("handle_size", 10))), "bold"))
        self.thumb.configure(fg=fg)
        try:
            self.root.attributes("-alpha", max(0.05, float(c.get("opacity", 1.0))))
        except tk.TclError:
            pass
        self.fit()

    def fit(self):
        """Feld genau so groß wie der Text."""
        content = self.text.get("1.0", "end-1c")
        lines = content.split("\n") or [""]
        px = max((self.font.measure(l) for l in lines), default=0)
        px = min(max(px, 8), max(100, int(self.cfg.get("text_width", 420))))
        zero = max(1, self.font.measure("0"))
        self.text.configure(width=int(px / zero) + 2)
        self.root.update_idletasks()
        try:
            n = self.text.count("1.0", "end-1c", "displaylines")
            n = n[0] if n else 1
        except tk.TclError:
            n = len(lines)
        self.text.configure(height=max(1, n))

    def after_edit(self):
        if self.showing_answer and not self.busy:
            self.showing_answer = False
            self.apply_style()
        self.update_marker()
        self.fit()

    def set_marker(self, letter):
        self.handle.configure(text=letter)

    def update_marker(self):
        if self.busy:
            return
        has_input = (bool(self.text.get("1.0", "end").strip()) or bool(self.image)) and not self.showing_answer
        self.set_marker("J" if has_input else "H")

    def set_text(self, s):
        self.text.delete("1.0", "end")
        self.text.insert("1.0", s)
        self.apply_style()

    def append(self, s):
        self.text.insert("end", s)
        self.fit()

    # ----- Fokus, Ziehen, immer oben
    def focus(self):
        """Overlay wirklich zum aktiven Fenster machen, damit Tastatureingaben ankommen."""
        if self.root.state() == "withdrawn":
            self.root.deiconify()
        self.root.attributes("-topmost", True)
        self.root.update_idletasks()
        try:
            u, k = ctypes.windll.user32, ctypes.windll.kernel32
            hwnd = u.GetAncestor(self.root.winfo_id(), 2) or self.root.winfo_id()
            fg = u.GetForegroundWindow()
            me = k.GetCurrentThreadId()
            other = u.GetWindowThreadProcessId(fg, None) if fg else 0
            attached = other and other != me and u.AttachThreadInput(me, other, True)
            try:
                u.ShowWindow(hwnd, 5)          # SW_SHOW
                u.BringWindowToTop(hwnd)
                u.SetForegroundWindow(hwnd)
                # Windows-Fokussperre: eine harmlose Tasteneingabe aus diesem Programm hebt sie auf
                for vk in (0xE8, 0x12):  # 0xE8 = unbelegte Taste, 0x12 = Alt (nur falls nötig)
                    if u.GetForegroundWindow() == hwnd:
                        break
                    u.keybd_event(vk, 0, 0, 0)
                    u.keybd_event(vk, 0, 2, 0)
                    u.SetForegroundWindow(hwnd)
                u.SetActiveWindow(hwnd)
                u.SetFocus(self.text.winfo_id())
            finally:
                if attached:
                    u.AttachThreadInput(me, other, False)
        except Exception:  # noqa: BLE001
            pass
        self.root.focus_force()
        self.text.focus_force()

    def write_here(self):
        """Hotkey: direkt ins Feld schreiben (Antwort wird beim Tippen ersetzt)."""
        self.focus()
        if self.showing_answer and not self.busy:
            self.text.tag_add("sel", "1.0", "end-1c")
            self.text.mark_set("insert", "end-1c")
        else:
            self.text.tag_remove("sel", "1.0", "end")
            self.text.mark_set("insert", "end-1c")
        self.text.see("insert")

    def on_handle_down(self, e):
        self._drag = (e.x_root - self.root.winfo_x(), e.y_root - self.root.winfo_y())
        self.focus()

    def on_handle_move(self, e):
        dx, dy = self._drag
        self.root.geometry(f"+{e.x_root - dx}+{e.y_root - dy}")

    def remember_position(self):
        self.cfg["overlay_x"] = self.root.winfo_x()
        self.cfg["overlay_y"] = self.root.winfo_y()
        core.update_config(overlay_x=self.cfg["overlay_x"], overlay_y=self.cfg["overlay_y"])

    def _camo(self, rgb):
        return camo_color(rgb, self.cfg.get("auto_contrast", 12))

    def sample_background(self):
        """Mittlere Hintergrundfarbe hinter dem Overlay messen und Textfarbe daran angleichen."""
        if self.cfg.get("auto_color") and not self.cfg.get("text_bg") and ImageGrab is not None \
                and self.root.state() != "withdrawn":
            try:
                u = ctypes.windll.user32
                hwnd = u.GetAncestor(self.root.winfo_id(), 2) or self.root.winfo_id()
                x, y = self.root.winfo_x(), self.root.winfo_y()
                w, h = max(self.root.winfo_width(), 8), max(self.root.winfo_height(), 8)
                vx, vy = u.GetSystemMetrics(76), u.GetSystemMetrics(77)
                vw, vh = u.GetSystemMetrics(78), u.GetSystemMetrics(79)
                # Overlay nur für Bildschirmaufnahmen ausblenden (auf dem Monitor bleibt es sichtbar)
                excluded = u.SetWindowDisplayAffinity(hwnd, 0x11)
                try:
                    if excluded:
                        box = (x, y, x + w, y + h)
                    else:  # Ausweichen: Streifen direkt über bzw. unter dem Overlay
                        box = (x, y - 8, x + w, y - 2) if y - 8 >= vy else (x, y + h + 2, x + w, y + h + 8)
                    box = (max(box[0], vx), max(box[1], vy), min(box[2], vx + vw), min(box[3], vy + vh))
                    img = ImageGrab.grab(bbox=box, all_screens=True)
                finally:
                    if excluded:
                        u.SetWindowDisplayAffinity(hwnd, 0)
                rgb = img.convert("RGB").resize((1, 1), 2).getpixel((0, 0))  # Mittelwert
                new = self._camo(rgb)
                old = self.auto_fg
                if old is None or max(abs(a - b) for a, b in zip(hex_rgb(new), hex_rgb(old))) > 4:
                    self.auto_fg = new
                    self.apply_style()
            except Exception:  # noqa: BLE001
                pass
        self.root.after(700, self.sample_background)

    def move_to_cursor(self):
        """Overlay mit der oberen linken Ecke an die Mausposition setzen."""
        u = ctypes.windll.user32
        pt = ctypes.wintypes.POINT()
        u.GetCursorPos(ctypes.byref(pt))
        vx, vy, vw, vh = (u.GetSystemMetrics(i) for i in (76, 77, 78, 79))
        w, h = self.root.winfo_width(), self.root.winfo_height()
        x = min(max(pt.x + 8, vx), max(vx, vx + vw - w))
        y = min(max(pt.y + 8, vy), max(vy, vy + vh - h))
        if self.root.state() == "withdrawn":
            self.root.deiconify()
        self.root.attributes("-topmost", True)
        self.root.geometry(f"+{x}+{y}")
        self.root.update_idletasks()
        self.remember_position()

    def reset_position(self):
        self.cfg.pop("overlay_x", None)
        self.cfg.pop("overlay_y", None)
        core.update_config(overlay_x=None, overlay_y=None)
        self.root.geometry(f"+{DEFAULT_POS[0]}+{DEFAULT_POS[1]}")

    def toggle_visible(self):
        if self.root.state() == "withdrawn":
            self.root.deiconify()
            self.root.attributes("-topmost", True)
        else:
            self.root.withdraw()

    def ensure_on_screen(self):
        u = ctypes.windll.user32
        vx, vy, vw, vh = (u.GetSystemMetrics(i) for i in (76, 77, 78, 79))
        x, y = self.root.winfo_x(), self.root.winfo_y()
        if x > vx + vw - 20 or x < vx - 200 or y > vy + vh - 20 or y < vy - 100:
            self.reset_position()

    def keep_on_top(self):
        try:
            if self.root.state() != "withdrawn":
                self.root.attributes("-topmost", True)
                self.root.lift()
                self.ensure_on_screen()
        except tk.TclError:
            return
        # Config-Änderungen aus dem Einstellungsfenster übernehmen
        cur = load_config()
        for k in ("overlay_x", "overlay_y"):
            if k in self.cfg:
                cur[k] = self.cfg[k]
        if cur != self.cfg:
            self.cfg = cur
            self.apply_style()
            self.reload_hotkeys()
        self.root.after(1000, self.keep_on_top)

    def start_hotkey(self):
        """Globale Hotkeys (Windows). Eigener Thread, bei Änderung neu registriert."""
        try:
            user32 = ctypes.windll.user32
        except AttributeError:
            return
        WM_HOTKEY, WM_APP = 0x312, 0x8000
        handlers = {"hotkey_focus": self.write_here, "hotkey_screenshot": self.take_screenshot,
                    "hotkey_send": self.submit, "hotkey_hide": self.toggle_visible,
                    "hotkey_settings": self.open_settings, "hotkey_move": self.move_to_cursor}
        names = {i + 1: key for i, (key, _label) in enumerate(core.HOTKEY_NAMES)}
        actions = {i: handlers[key] for i, key in names.items()}

        def register():
            failed = []
            for i in actions:
                user32.UnregisterHotKey(None, i)
            for i, key in names.items():
                hk = parse_hotkey(self.cfg.get(key, ""))
                if hk and not user32.RegisterHotKey(None, i, hk[0] | 0x4000, hk[1]):
                    failed.append(self.cfg.get(key))
            if failed:
                self.root.after(0, self.flash, "Hotkey belegt: " + ", ".join(failed))

        def loop():
            self._hk_tid = ctypes.windll.kernel32.GetCurrentThreadId()
            msg = ctypes.wintypes.MSG()
            user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 0)  # Nachrichtenschlange anlegen
            register()
            while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) != 0:
                if msg.message == WM_HOTKEY and msg.wParam in actions:
                    self.root.after(0, actions[msg.wParam])
                elif msg.message == WM_APP:
                    register()

        self._WM_APP = WM_APP
        threading.Thread(target=loop, daemon=True).start()

    def preview_area(self, w, h, seconds=4):
        """Zeigt kurz einen roten Rahmen in Screenshot-Größe, der der Maus folgt."""
        u = ctypes.windll.user32
        win = tk.Toplevel(self.root)
        win.overrideredirect(True)
        win.attributes("-topmost", True)
        win.configure(bg=KEY_COLOR)
        win.attributes("-transparentcolor", KEY_COLOR)
        cv = tk.Canvas(win, width=w, height=h, bg=KEY_COLOR, highlightthickness=0)
        cv.pack()
        cv.create_rectangle(2, 2, w - 2, h - 2, outline="#ff2020", width=3)
        cv.create_text(w // 2, 14, text=f"{w}×{h} px", fill="#ff2020", font=("Segoe UI", 10, "bold"))
        end = [seconds * 30]

        def tick():
            if end[0] <= 0:
                win.destroy()
                return
            end[0] -= 1
            pt = ctypes.wintypes.POINT()
            u.GetCursorPos(ctypes.byref(pt))
            vx, vy, vw, vh = (u.GetSystemMetrics(i) for i in (76, 77, 78, 79))
            x0 = min(max(pt.x - w // 2, vx), vx + vw - w)
            y0 = min(max(pt.y - h // 2, vy), vy + vh - h)
            win.geometry(f"{w}x{h}+{x0}+{y0}")
            win.after(33, tick)
        tick()

    def reload_hotkeys(self):
        if self._hk_tid:
            ctypes.windll.user32.PostThreadMessageW(self._hk_tid, self._WM_APP, 0, 0)

    def flash(self, msg):
        if not self.busy and not self.text.get("1.0", "end").strip():
            self.set_text(msg)

    # ----- Screenshot um die Maus
    def show_preview(self, img=None):
        if img is None or not self.cfg.get("preview", True) or ImageTk is None:
            self.thumb.configure(image="", text="")
            self.thumb.grid_remove()
            self.thumb_img = None
            self.fit()
            return
        t = img.copy()
        pw = max(60, int(self.cfg.get("preview_w", 240)))
        t.thumbnail((pw, pw * 3))
        self.thumb_img = ImageTk.PhotoImage(t)
        self.thumb.configure(image=self.thumb_img, text=f"{img.width}×{img.height} px")
        self.thumb.grid()
        self.fit()

    def take_screenshot(self):
        if ImageGrab is None or self.busy:
            return
        u = ctypes.windll.user32
        pt = ctypes.wintypes.POINT()
        u.GetCursorPos(ctypes.byref(pt))
        vx, vy = u.GetSystemMetrics(76), u.GetSystemMetrics(77)  # virtueller Bildschirm
        vw, vh = u.GetSystemMetrics(78), u.GetSystemMetrics(79)
        w = max(50, min(int(self.cfg.get("shot_w", 600)), vw))
        h = max(50, min(int(self.cfg.get("shot_h", 400)), vh))
        x0 = min(max(pt.x - w // 2, vx), vx + vw - w)
        y0 = min(max(pt.y - h // 2, vy), vy + vh - h)
        # Overlay kurz unsichtbar machen, damit es nicht mit im Bild ist
        self.root.attributes("-alpha", 0.0)
        self.root.update()
        err = ""
        try:
            img = ImageGrab.grab(bbox=(x0, y0, x0 + w, y0 + h), all_screens=True)
        except Exception as e:  # noqa: BLE001
            img, err = None, str(e)
        self.root.attributes("-alpha", max(0.05, float(self.cfg.get("opacity", 1.0))))
        if img is None:
            self.set_text(f"[Screenshot fehlgeschlagen: {err}]")
            return
        buf = io.BytesIO()
        img.convert("RGB").save(buf, "PNG")
        self.image = buf.getvalue()
        self.show_preview(img)
        self.showing_answer = False
        self.set_text(text_with_image_tag(self.text.get("1.0", "end")))
        self.update_marker()
        if self.cfg.get("shot_focus", True):
            self.focus()

    # ----- Tasten / Menü
    def on_paste(self, event=None):
        try:
            data = self.root.clipboard_get()
        except tk.TclError:
            return "break"
        try:
            self.text.delete("sel.first", "sel.last")
        except tk.TclError:
            pass
        self.text.insert("insert", data)
        self.after_edit()
        return "break"

    def on_enter(self, event):
        self.submit()
        return "break"

    def popup_menu(self, e):
        self.menu.tk_popup(e.x_root, e.y_root)
        self.menu.grab_release()

    def clear(self):
        if not self.busy:
            self.image = None
            self.show_preview(None)
            self.showing_answer = False
            self.set_text("")
            self.update_marker()
        return "break"

    def restore_input(self):
        if self.last_input and not self.busy:
            self.showing_answer = False
            self.set_text(self.last_input)
            self.update_marker()

    def quit(self):
        self.root.destroy()

    # ----- Anfrage
    def api_key(self):
        return api_key_for(self.cfg)

    def submit(self):
        if self.busy:
            return
        image = self.image
        prompt = strip_prompt(self.text.get("1.0", "end"), bool(image))
        if not prompt:
            return
        if not self.api_key():
            self.set_text("Kein Key – Rechtsklick auf H → Einstellungen")
            return
        self.last_input = prompt
        self.image = None
        self.show_preview(None)
        self.busy = True
        self.showing_answer = True
        self.set_marker("J")
        self.set_text("…")
        self._first_chunk = True
        threading.Thread(target=self.run_request, args=(prompt, image), daemon=True).start()

    def emit(self, chunk):
        def ui():
            if self._first_chunk:
                self._first_chunk = False
                self.text.delete("1.0", "end")
            self.append(chunk)
        self.root.after(0, ui)

    def finish(self, error=None):
        def ui():
            self.busy = False
            self.set_marker("H")
            if error:
                if self._first_chunk:
                    self.set_text(self.last_input)
                    self.showing_answer = False
                    self.append(f"\n[{error}]")
                else:
                    self.append(f" [{error}]")
        self.root.after(0, ui)

    def run_request(self, prompt, image=None):
        try:
            stream_answer(self.cfg, prompt, self.emit, image)
            self.finish()
        except AnswerError as e:
            self.finish(str(e))
        except Exception as e:  # noqa: BLE001
            self.finish(f"Fehler: {e}")

    # ----- Einstellungen
    def open_settings(self):
        w = getattr(self, "_settings_win", None)
        try:
            if w is not None and w.winfo_exists():
                w.deiconify()
                w.lift()
                w.focus_force()
                return
        except tk.TclError:
            pass

        def saved():
            self.cfg = load_config()
            self.apply_style()
            self.reload_hotkeys()

        self._settings_win = settings_ui.open_settings(
            self.root, validate_hotkey=lambda s: parse_hotkey(s) is not None, on_saved=saved,
            on_preview=self.preview_area, on_reset=self.reset_position, on_update_check=self.check_updates)

    # ----- Updates
    def check_updates(self):
        if self.busy:
            return
        self.flash_force("Suche nach Updates …")

        def work():
            import updater
            try:
                info = updater.check(timeout=8)
                if not info:
                    self.root.after(0, self.flash_force, f"Aktuell (Version {core.VERSION})")
                    return
                self.root.after(0, self.flash_force, f"Update auf {info['tag']} wird installiert …")
                updater.apply(info)
                self.root.after(0, self.restart_after_update)
            except Exception as e:  # noqa: BLE001
                self.root.after(0, self.flash_force, f"Update fehlgeschlagen: {e}")
        threading.Thread(target=work, daemon=True).start()

    def flash_force(self, msg):
        if not self.busy:
            self.showing_answer = False
            self.set_text(msg)

    def restart_after_update(self):
        import launcher
        launcher.restart()
        self.quit()


def main():
    try:  # scharfe Schrift auf Hochauflösungs-Bildschirmen
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:  # noqa: BLE001
        pass
    root = tk.Tk()
    root.title("Aufgaben-Löser")
    Overlay(root)
    root.mainloop()


if __name__ == "__main__":
    main()
