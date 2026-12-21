"""Einstellungsfenster (Tkinter) – unter Windows im Overlay, auf dem Mac als eigenes kleines Programm."""

import os
import sys
import tkinter as tk
import tkinter.font as tkfont
from tkinter import colorchooser, messagebox, ttk

import core
from core import DEFAULTS, EFFORTS, GEMINI_MODELS, HOTKEY_NAMES, MODELS, MODIFIER_KEYS, PROVIDERS, VERSION

# Modifier-Bits im Tk-Tastenereignis
if core.IS_MAC:
    STATE_BITS = [(0x4, "ctrl"), (0x10, "alt"), (0x1, "shift"), (0x8, "cmd")]
else:
    STATE_BITS = [(0x4, "ctrl"), (0x20000, "alt"), (0x1, "shift")]


def open_settings(master, validate_hotkey=None, on_saved=None, on_preview=None, on_reset=None,
                  on_update_check=None):
    """Öffnet das Einstellungsfenster und gibt das Toplevel zurück."""
    validate_hotkey = validate_hotkey or (lambda s: core.split_hotkey(s) is not None)
    win = tk.Toplevel(master)
    win.title("Aufgaben-Löser – Einstellungen")
    win.attributes("-topmost", True)
    win.resizable(False, False)
    outer = ttk.Frame(win, padding=10)
    outer.pack(fill="both", expand=True)
    nb = ttk.Notebook(outer)
    nb.pack(fill="both", expand=True)
    c = core.load_config()
    st = {"f": None, "row": 0}

    def tab(title):
        fr = ttk.Frame(nb, padding=10)
        nb.add(fr, text=title)
        st["f"], st["row"] = fr, 0

    def label(t):
        ttk.Label(st["f"], text=t).grid(row=st["row"], column=0, sticky="w", pady=3, padx=(0, 8))

    def put(widget, sticky="w"):
        widget.grid(row=st["row"], column=1, sticky=sticky)
        st["row"] += 1
        return widget

    def entry_var(text, key, show=None, width=40):
        label(text)
        v = tk.StringVar(value=c[key])
        put(ttk.Entry(st["f"], textvariable=v, show=show, width=width), "we")
        return v

    def combo(text, key, values, readonly=False, width=24):
        label(text)
        v = tk.StringVar(value=c[key])
        put(ttk.Combobox(st["f"], textvariable=v, values=values, width=width,
                         state="readonly" if readonly else "normal"))
        return v

    def spin(text, key, lo, hi, inc=1, width=6):
        label(text)
        v = tk.IntVar(value=int(c.get(key) or 0))
        put(ttk.Spinbox(st["f"], from_=lo, to=hi, increment=inc, textvariable=v, width=width))
        return v

    def check(text, key):
        v = tk.BooleanVar(value=bool(c.get(key)))
        put(ttk.Checkbutton(st["f"], text=text, variable=v))
        return v

    colors = {}

    def color(text, key, allow_none=False):
        label(text)
        fr = ttk.Frame(st["f"])
        colors[key] = c.get(key) or ""
        b = tk.Button(fr, width=6, relief="flat", bg=colors[key] or "#dddddd",
                      text="" if colors[key] else "keine")

        def pick():
            res = colorchooser.askcolor(colors[key] or "#000000", parent=win)[1]
            if res:
                colors[key] = res
                b.configure(bg=res, text="")

        def none():
            colors[key] = ""
            b.configure(bg="#dddddd", text="keine")
        b.configure(command=pick)
        b.pack(side="left")
        if allow_none:
            ttk.Button(fr, text="entfernen", command=none, width=9).pack(side="left", padx=4)
        put(fr)

    def hotkey(text, key):
        label(text)
        v = tk.StringVar(value=c.get(key, ""))
        fr = ttk.Frame(st["f"])
        e = ttk.Entry(fr, textvariable=v, width=24, state="readonly")
        e.pack(side="left")
        manual = {"on": False}

        def toggle_manual():
            manual["on"] = not manual["on"]
            e.configure(state="normal" if manual["on"] else "readonly")
            e.focus_set()
        ttk.Button(fr, text="✎", width=3, command=toggle_manual).pack(side="left", padx=4)
        put(fr)
        e.bind("<Button-1>", lambda ev: e.focus_set())

        def on_key(ev):
            if manual["on"]:
                return None
            k = (ev.keysym or "").lower()
            if k in ("delete", "backspace"):
                v.set("")
                return "break"
            if k in MODIFIER_KEYS or not k or k == "??":
                return "break"
            parts = [name for bit, name in STATE_BITS if ev.state & bit]
            parts.append(k)
            combo_s = "+".join(parts)
            if validate_hotkey(combo_s):
                v.set(combo_s)
            return "break"
        e.bind("<KeyPress>", on_key)
        return v

    # ---- KI
    tab("KI")
    v_prov = combo("Anbieter", "provider", PROVIDERS, readonly=True)
    v_gkey = entry_var("Gemini-Key", "gemini_key", show="•")
    v_gmodel = combo("Gemini-Modell", "gemini_model", GEMINI_MODELS)
    v_key = entry_var("Claude-Key", "api_key", show="•")
    v_model = combo("Claude-Modell", "model", MODELS)
    v_eff = combo("Claude-Gründlichkeit", "effort", EFFORTS, readonly=True, width=10)
    label("Anweisung")
    t_sys = tk.Text(st["f"], width=40, height=6, wrap="word")
    t_sys.insert("1.0", c["system_prompt"])
    put(t_sys, "we")

    # ---- Hotkeys & Screenshot
    tab("Hotkeys & Screenshot")
    hint = "Feld anklicken, dann Tasten drücken · Entf = löschen · ✎ = von Hand eintippen"
    ttk.Label(st["f"], text=hint, foreground="#777").grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 6))
    st["row"] = 1
    hk_vars = {key: hotkey(text, key) for key, text in HOTKEY_NAMES}
    label("Screenshot-Größe")
    sz = ttk.Frame(st["f"])
    v_sw = tk.IntVar(value=int(c["shot_w"]))
    v_sh = tk.IntVar(value=int(c["shot_h"]))
    ttk.Spinbox(sz, from_=50, to=8000, increment=50, textvariable=v_sw, width=6).pack(side="left")
    ttk.Label(sz, text=" × ").pack(side="left")
    ttk.Spinbox(sz, from_=50, to=8000, increment=50, textvariable=v_sh, width=6).pack(side="left")
    if on_preview:
        ttk.Button(sz, text="Bereich zeigen",
                   command=lambda: on_preview(max(50, int(v_sw.get())), max(50, int(v_sh.get())))
                   ).pack(side="left", padx=8)
    put(sz)
    v_prev = check("Vorschau des Screenshots im Feld anzeigen", "preview")
    v_prevw = spin("Breite der Vorschau", "preview_w", 60, 1000, 20)
    v_sfocus = check("Nach Screenshot Feld aktivieren (damit Enter geht)", "shot_focus")

    # ---- Design
    tab("Design")
    families = sorted(set(tkfont.families()))
    v_font = combo("Schriftart", "font_family", families)
    v_size = spin("Schriftgröße", "font_size", 3, 60)
    v_asize = spin("Größe der Antwort (0 = automatisch)", "answer_font_size", 0, 60)
    v_bold = check("Fett", "bold")
    v_italic = check("Kursiv", "italic")
    v_auto = check("Textfarbe automatisch an den Hintergrund angleichen", "auto_color")
    v_autoc = spin("   Abstand zum Hintergrund (%, 0 = unsichtbar)", "auto_contrast", 0, 60)
    color("Textfarbe (Eingabe)", "fg")
    color("Textfarbe der Antwort", "answer_fg", allow_none=True)
    color("Hintergrund hinter Text", "text_bg", allow_none=True)
    color("Farbe des H/J", "handle_color")
    v_hsize = spin("Größe des H/J", "handle_size", 6, 40)
    v_tw = spin("Max. Textbreite", "text_width", 100, 3000, 20)
    label("Deckkraft")
    v_op = tk.DoubleVar(value=float(c["opacity"]))
    put(ttk.Scale(st["f"], from_=0.05, to=1.0, variable=v_op), "we")
    if on_reset:
        label("Position")
        put(ttk.Button(st["f"], text="Auf Standard zurücksetzen", command=on_reset))

    # ---- Updates
    tab("Updates")
    label("Installierte Version")
    put(ttk.Label(st["f"], text=VERSION))
    v_autoupd = check("Beim Start automatisch nach Updates suchen", "auto_update")
    if on_update_check:
        label("")
        put(ttk.Button(st["f"], text="Jetzt nach Updates suchen",
                       command=lambda: (win.destroy(), on_update_check())))

    def save():
        c.update(
            provider=v_prov.get(),
            gemini_key=v_gkey.get().strip(),
            gemini_model=v_gmodel.get().strip() or DEFAULTS["gemini_model"],
            api_key=v_key.get().strip(),
            model=v_model.get().strip() or DEFAULTS["model"],
            effort=v_eff.get(),
            system_prompt=t_sys.get("1.0", "end").strip() or DEFAULTS["system_prompt"],
            shot_w=int(v_sw.get()), shot_h=int(v_sh.get()), shot_focus=v_sfocus.get(),
            preview=v_prev.get(), preview_w=int(v_prevw.get()),
            font_family=v_font.get().strip() or DEFAULTS["font_family"],
            font_size=int(v_size.get()), answer_font_size=int(v_asize.get()),
            bold=v_bold.get(), italic=v_italic.get(), auto_color=v_auto.get(),
            auto_contrast=int(v_autoc.get()),
            fg=colors["fg"] or "#000000", answer_fg=colors["answer_fg"], text_bg=colors["text_bg"],
            handle_color=colors["handle_color"] or "#000000", handle_size=int(v_hsize.get()),
            text_width=int(v_tw.get()), opacity=round(float(v_op.get()), 2),
            auto_update=v_autoupd.get(),
        )
        for key, var in hk_vars.items():
            c[key] = var.get().strip()
        cur = core.load_config()  # Position/Anfragen nicht überschreiben (evtl. gerade geändert)
        for k in ("overlay_x", "overlay_y", "overlay_top", "_request"):
            if k in cur:
                c[k] = cur[k]
            else:
                c.pop(k, None)
        err = core.save_config(c)
        if err:
            messagebox.showerror("Fehler", f"Konnte Einstellungen nicht speichern:\n{err}", parent=win)
            return
        if on_saved:
            on_saved()
        win.destroy()

    btns = ttk.Frame(outer)
    btns.pack(fill="x", pady=(10, 0))
    ttk.Button(btns, text="Abbrechen", command=win.destroy).pack(side="right", padx=4)
    ttk.Button(btns, text="Speichern", command=save).pack(side="right")
    win.lift()
    win.focus_force()
    return win


def main_standalone():
    """Eigenständiges Einstellungsfenster (Mac). Wünsche ans Overlay gehen über die Config-Datei."""
    root = tk.Tk()
    root.withdraw()

    def request(value):
        core.update_config(_request=value)

    win = open_settings(
        root,
        on_preview=lambda w, h: request(f"preview:{w}:{h}"),
        on_reset=lambda: request("reset"),
        on_update_check=lambda: request("update"),
    )
    win.bind("<Destroy>", lambda e: root.after(50, root.destroy) if e.widget is win else None)

    def bring_front():
        """Fenster nach vorne holen (macOS lässt Hintergrundprozesse sonst hinter anderen Apps)."""
        try:
            win.deiconify()
            win.lift()
            win.attributes("-topmost", True)
            win.focus_force()
        except tk.TclError:
            return
        if sys.platform == "darwin":
            try:
                from AppKit import NSApplication, NSRunningApplication
                NSApplication.sharedApplication().activateIgnoringOtherApps_(True)
                NSRunningApplication.currentApplication().activateWithOptions_(3)
            except Exception:  # noqa: BLE001
                pass
            try:
                import subprocess
                subprocess.run(["osascript", "-e",
                                f'tell application "System Events" to set frontmost of (first process whose unix id is {os.getpid()}) to true'],
                               timeout=5, capture_output=True)
            except Exception:  # noqa: BLE001
                pass

    for delay in (50, 400, 1200):
        root.after(delay, bring_front)
    root.mainloop()


if __name__ == "__main__":
    main_standalone()
