#!/usr/bin/env python3
"""Aufgaben-Löser – Overlay für macOS.

- Kein Fenster, kein Hintergrund: nur der Text und ein kleines „H“.
- Liegt über allen Apps, auf jedem Desktop und über Vollbild-Apps.
- Das Feld ist immer genau so groß wie der Text.

Bedienung:
  Klick auf „H“        Feld aktivieren (dann Cmd+V, Enter)
  „H“ ziehen           verschieben
  Rechtsklick auf „H“  Menü (Einstellungen, Leeren, Updates, Beenden)
  Enter                abschicken      Shift+Enter  neue Zeile
  Esc                  Feld leeren     Cmd+Z        rückgängig
  Globale Hotkeys (einstellbar, brauchen „Bedienungshilfen“-Freigabe):
  direkt schreiben, Screenshot um die Maus, abschicken, ein-/ausblenden, Einstellungen, Feld zur Maus.
  Screenshots brauchen die Freigabe „Bildschirmaufnahme“.
"""

import os
import subprocess
import sys
import tempfile
import threading
import time

APP_DIR = os.path.dirname(os.path.abspath(__file__))
if APP_DIR not in sys.path:
    sys.path.insert(0, APP_DIR)

import objc  # noqa: E402
from AppKit import (  # noqa: E402
    NSApp,
    NSApplication,
    NSBackingStoreBuffered,
    NSBezierPath,
    NSBitmapImageRep,
    NSColor,
    NSColorSpace,
    NSEvent,
    NSFont,
    NSFontManager,
    NSImage,
    NSImageView,
    NSMenu,
    NSMenuItem,
    NSPanel,
    NSScreen,
    NSTextField,
    NSTextView,
    NSView,
)
from Foundation import NSData, NSMakeRect, NSObject, NSTimer  # noqa: E402
from PyObjCTools import AppHelper  # noqa: E402

import core  # noqa: E402
from core import (api_key_for, AnswerError, camo_color, hex_rgb, load_config,  # noqa: E402
                  stream_answer, strip_prompt, text_with_image_tag)

try:
    import Quartz
except ImportError:  # nur für die automatische Farbe nötig
    Quartz = None

try:
    from ApplicationServices import AXIsProcessTrusted, AXIsProcessTrustedWithOptions
except ImportError:
    AXIsProcessTrusted = AXIsProcessTrustedWithOptions = None

SHIFT, CTRL, ALT, CMD = 1 << 17, 1 << 18, 1 << 19, 1 << 20
MOD_MASK = SHIFT | CTRL | ALT | CMD
MOD_BITS = {"shift": SHIFT, "ctrl": CTRL, "alt": ALT, "cmd": CMD, "win": CMD}
KEY_DOWN_MASK = 1 << 10
BORDERLESS, NONACTIVATING = 0, 1 << 7
KEYCODES = {"return": (36, 76), "enter": (36, 76), "space": (49,), "tab": (48,), "escape": (53,),
            "esc": (53,), "backspace": (51,), "delete": (117,), "home": (115,), "end": (119,),
            "prior": (116,), "next": (121,), "left": (123,), "right": (124,), "down": (125,), "up": (126,)}
FKEYS = [122, 120, 99, 118, 96, 97, 98, 100, 101, 109, 103, 111, 105, 107, 113, 106, 64, 79, 80, 90]

ctrl = None  # der Controller (wird in main gesetzt)


def ns_color(h, alpha=1.0):
    r, g, b = (v / 255 for v in hex_rgb(h))
    return NSColor.colorWithSRGBRed_green_blue_alpha_(r, g, b, alpha)


def parse_hotkey(text):
    """'cmd+alt+h' -> (Modifier-Maske, Prüffunktion(event)) oder None."""
    sp = core.split_hotkey(text)
    if not sp:
        return None
    mods_set, key = sp
    need = 0
    for m in mods_set:
        need |= MOD_BITS[m]
    if key in KEYCODES:
        codes = KEYCODES[key]
        return need, lambda ev: ev.keyCode() in codes
    if key[0] == "f" and key[1:].isdigit() and int(key[1:]) <= len(FKEYS):
        code = FKEYS[int(key[1:]) - 1]
        return need, lambda ev: ev.keyCode() == code
    ch = core.key_char(key)
    if ch is None:
        return None
    ch = ch.lower()

    def match(ev):
        a = (ev.charactersIgnoringModifiers() or "").lower()
        b = (ev.characters() or "").lower()
        return ch in (a, b)
    return need, match


def screen_union():
    """Alle Bildschirme zusammen, in Koordinaten mit Ursprung oben links (wie screencapture)."""
    screens = NSScreen.screens()
    main_h = screens[0].frame().size.height
    xs, ys, xe, ye = [], [], [], []
    for s in screens:
        f = s.frame()
        xs.append(f.origin.x)
        xe.append(f.origin.x + f.size.width)
        ys.append(main_h - (f.origin.y + f.size.height))
        ye.append(main_h - f.origin.y)
    return min(xs), min(ys), max(xe), max(ye), main_h


class OverlayPanel(NSPanel):
    def canBecomeKeyWindow(self):
        return True

    def canBecomeMainWindow(self):
        return False


class Handle(NSTextField):
    """Das sichtbare „H“: anklicken = aktivieren, ziehen = verschieben."""

    def mouseDown_(self, event):
        ctrl.focus()
        self.window().performWindowDragWithEvent_(event)
        ctrl.remember_position()

    def rightMouseDown_(self, event):
        NSMenu.popUpContextMenu_withEvent_forView_(ctrl.menu, event, self)


class InputTextView(NSTextView):
    """Textfeld, das Cmd+V/C/X/A/Z auch ohne Menüleiste versteht."""

    def performKeyEquivalent_(self, event):
        if event.modifierFlags() & CMD:
            key = (event.charactersIgnoringModifiers() or "").lower()
            shift = bool(event.modifierFlags() & SHIFT)
            if key == "v":
                self.paste_(None)
                return True
            if key == "c":
                self.copy_(None)
                return True
            if key == "x":
                self.cut_(None)
                return True
            if key == "a":
                self.selectAll_(None)
                return True
            if key == "z":
                um = self.undoManager()
                if um is not None:
                    um.redo() if shift else um.undo()
                return True
        return objc.super(InputTextView, self).performKeyEquivalent_(event)

    def paste_(self, sender):
        self.pasteAsPlainText_(sender)  # immer als reinen Text einfügen

    def rightMouseDown_(self, event):
        NSMenu.popUpContextMenu_withEvent_forView_(ctrl.menu, event, self)


class FrameView(NSView):
    """Roter Rahmen für die Screenshot-Bereich-Vorschau."""

    def drawRect_(self, rect):
        NSColor.colorWithSRGBRed_green_blue_alpha_(1, 0.13, 0.13, 1).set()
        b = self.bounds()
        path = NSBezierPath.bezierPathWithRect_(NSMakeRect(1.5, 1.5, b.size.width - 3, b.size.height - 3))
        path.setLineWidth_(3)
        path.stroke()


class Controller(NSObject):
    def init(self):
        self = objc.super(Controller, self).init()
        self.cfg = load_config()
        self.cfg_mtime = self._mtime()
        self.busy = False
        self.showing_answer = False
        self.last_input = ""
        self.image = None  # wartender Screenshot (PNG-Bytes)
        self.visible = True
        self.auto_fg = None
        self.hotkeys = []
        self.monitors = []
        self.trusted = None
        self._first_chunk = True
        self._last_sample = 0
        self._preview_panel = None
        self.build()
        return self

    # ---------- Aufbau ----------
    @objc.python_method
    def build(self):
        vf = NSScreen.mainScreen().visibleFrame()
        x = self.cfg.get("overlay_x", vf.origin.x + 80)
        top = self.cfg.get("overlay_top", vf.origin.y + vf.size.height - 40)
        panel = OverlayPanel.alloc().initWithContentRect_styleMask_backing_defer_(
            NSMakeRect(x, top - 20, 40, 20), BORDERLESS | NONACTIVATING, NSBackingStoreBuffered, False)
        panel.setOpaque_(False)
        panel.setBackgroundColor_(NSColor.clearColor())
        panel.setHasShadow_(False)
        panel.setIgnoresMouseEvents_(False)
        panel.setBecomesKeyOnlyIfNeeded_(False)
        panel.setHidesOnDeactivate_(False)
        panel.setFloatingPanel_(True)
        panel.setLevel_(25)  # über normalen Fenstern
        # auf allen Desktops + stillstehend + über Vollbild-Apps
        panel.setCollectionBehavior_((1 << 0) | (1 << 4) | (1 << 8))
        self.panel = panel

        content = NSView.alloc().initWithFrame_(NSMakeRect(0, 0, 40, 20))
        panel.setContentView_(content)

        h = Handle.alloc().initWithFrame_(NSMakeRect(0, 0, 14, 16))
        h.setStringValue_("H")
        h.setBezeled_(False)
        h.setDrawsBackground_(False)
        h.setEditable_(False)
        h.setSelectable_(False)
        content.addSubview_(h)
        self.handle = h

        tv = InputTextView.alloc().initWithFrame_(NSMakeRect(16, 0, 10, 16))
        tv.setDrawsBackground_(False)
        tv.setRichText_(False)
        tv.setAllowsUndo_(True)
        tv.setAutomaticQuoteSubstitutionEnabled_(False)
        tv.setAutomaticDashSubstitutionEnabled_(False)
        tv.setAutomaticSpellingCorrectionEnabled_(False)
        tv.setContinuousSpellCheckingEnabled_(False)
        tv.setHorizontallyResizable_(False)
        tv.setVerticallyResizable_(False)
        tv.textContainer().setWidthTracksTextView_(False)
        tv.textContainer().setLineFragmentPadding_(1)
        tv.setTextContainerInset_((0, 0))
        tv.setDelegate_(self)
        content.addSubview_(tv)
        self.tv = tv

        thumb = NSImageView.alloc().initWithFrame_(NSMakeRect(0, 0, 10, 10))
        thumb.setHidden_(True)
        content.addSubview_(thumb)
        self.thumb = thumb
        lbl = NSTextField.alloc().initWithFrame_(NSMakeRect(0, 0, 10, 10))
        lbl.setBezeled_(False)
        lbl.setDrawsBackground_(False)
        lbl.setEditable_(False)
        lbl.setSelectable_(False)
        lbl.setHidden_(True)
        content.addSubview_(lbl)
        self.thumb_label = lbl

        menu = NSMenu.alloc().init()
        for title, sel in (("Einstellungen…", "openSettings:"), ("Leeren", "clearText:"),
                           ("Position zurücksetzen", "resetPosition:"), ("Ausblenden", "toggleVisible:"),
                           ("Screenshot-Bereich zeigen", "showArea:"),
                           ("Letzte Eingabe zurück", "restoreInput:"), ("Nach Updates suchen", "checkUpdates:"),
                           ("Beenden", "quitApp:")):
            item = NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(title, sel, "")
            item.setTarget_(self)
            menu.addItem_(item)
        self.menu = menu

        self.apply_style()
        panel.orderFrontRegardless()
        self.fit()
        NSTimer.scheduledTimerWithTimeInterval_target_selector_userInfo_repeats_(1.0, self, "tick:", None, True)
        NSTimer.scheduledTimerWithTimeInterval_target_selector_userInfo_repeats_(0.7, self, "sample:", None, True)
        self.check_trust(prompt=True)
        self.install_hotkeys()
        if not api_key_for(self.cfg):
            self.set_text("Rechtsklick auf H → Einstellungen → Key eintragen")

    # ---------- Darstellung ----------
    @objc.python_method
    def set_marker(self, letter):
        self.handle.setStringValue_(letter)
        self.handle.sizeToFit()
        self.fit()

    @objc.python_method
    def update_marker(self):
        if self.busy:
            return
        has_input = (bool(self.tv.string().strip()) or bool(self.image)) and not self.showing_answer
        self.set_marker("J" if has_input else "H")

    @objc.python_method
    def make_font(self, family, size, bold, italic):
        traits = (2 if bold else 0) | (1 if italic else 0)
        font = NSFontManager.sharedFontManager().fontWithFamily_traits_weight_size_(family, traits, 5, size)
        if font is None:
            font = NSFont.fontWithName_size_(family, size) or NSFont.systemFontOfSize_(size)
            if bold:
                font = NSFontManager.sharedFontManager().convertFont_toHaveTrait_(font, 2)
        return font

    @objc.python_method
    def apply_style(self):
        c = self.cfg
        size = max(3, int(c.get("font_size", 12)))
        fg = c.get("fg", "#000000")
        if self.showing_answer:
            asz = int(c.get("answer_font_size", 0) or 0)
            size = max(3, asz if asz > 0 else size - 1)
            fg = c.get("answer_fg") or fg
        handle_color = c.get("handle_color", "#000000")
        if c.get("auto_color"):
            bg = c.get("text_bg")
            auto = camo_color(hex_rgb(bg), c.get("auto_contrast", 12)) if bg else self.auto_fg
            if auto:
                fg = handle_color = auto
        font = self.make_font(c.get("font_family", "Helvetica"), size, c.get("bold"), c.get("italic"))
        color = ns_color(fg)
        self.tv.setFont_(font)
        self.tv.setTextColor_(color)
        self.tv.setInsertionPointColor_(color)
        self.tv.setTypingAttributes_({"NSFont": font, "NSColor": color})
        if c.get("text_bg"):
            self.tv.setDrawsBackground_(True)
            self.tv.setBackgroundColor_(ns_color(c["text_bg"]))
        else:
            self.tv.setDrawsBackground_(False)
        self.tv.textContainer().setContainerSize_((max(100, int(c.get("text_width", 420))), 1e7))
        self.handle.setFont_(NSFont.boldSystemFontOfSize_(max(6, int(c.get("handle_size", 12)))))
        self.handle.setTextColor_(ns_color(handle_color))
        self.handle.sizeToFit()
        self.thumb_label.setFont_(NSFont.systemFontOfSize_(9))
        self.thumb_label.setTextColor_(color)
        self.panel.setAlphaValue_(max(0.05, float(c.get("opacity", 1.0))))
        self.fit()

    @objc.python_method
    def _mtime(self):
        try:
            return os.path.getmtime(core.CONFIG_PATH)
        except OSError:
            return 0

    # ---------- Größe an Text anpassen ----------
    @objc.python_method
    def fit(self):
        tv = self.tv
        lm, tc = tv.layoutManager(), tv.textContainer()
        lm.ensureLayoutForTextContainer_(tc)
        used = lm.usedRectForTextContainer_(tc)
        font = tv.font()
        line_h = lm.defaultLineHeightForFont_(font) if font else 14
        tw = max(4, used.size.width + 4)
        th = max(line_h, used.size.height)
        hw, hh = self.handle.frame().size.width, self.handle.frame().size.height
        pw, ph, lh = 0, 0, 0
        if not self.thumb.isHidden() and self.thumb.image() is not None:
            img = self.thumb.image().size()
            pw = max(60, int(self.cfg.get("preview_w", 240)))
            ph = pw * img.height / max(1, img.width)
            lh = 13
        width = hw + 2 + max(tw, pw)
        height = max(hh, th) + (ph + lh + 2 if pw else 0)
        frame = self.panel.frame()
        top = frame.origin.y + frame.size.height
        self.panel.setFrame_display_(NSMakeRect(frame.origin.x, top - height, width, height), True)
        self.handle.setFrameOrigin_((0, height - hh))
        tv.setFrame_(NSMakeRect(hw + 2, height - th, tw, th))
        if pw:
            self.thumb.setFrame_(NSMakeRect(hw + 2, lh, pw, ph))
            self.thumb_label.setFrame_(NSMakeRect(hw + 2, 0, max(pw, 80), lh))

    def textDidChange_(self, notification):
        if self.showing_answer and not self.busy:
            self.showing_answer = False  # Nutzer tippt/fügt neu ein → wieder Eingabe-Modus
            self.apply_style()
        self.update_marker()
        self.fit()

    # ---------- Tasten im Feld ----------
    def textView_doCommandBySelector_(self, tv, sel):
        name = sel.decode() if isinstance(sel, bytes) else str(sel)
        if name == "insertNewline:":
            if NSEvent.modifierFlags() & SHIFT:
                return False
            self.submit()
            return True
        if name == "cancelOperation:":
            self.clearText_(None)
            return True
        return False

    # ---------- Globale Hotkeys ----------
    @objc.python_method
    def check_trust(self, prompt=False):
        if AXIsProcessTrusted is None:
            self.trusted = True
            return True
        try:
            if prompt:
                ok = AXIsProcessTrustedWithOptions({"AXTrustedCheckOptionPrompt": True})
            else:
                ok = AXIsProcessTrusted()
        except Exception:  # noqa: BLE001
            ok = True
        was = self.trusted
        self.trusted = bool(ok)
        if was is False and self.trusted:
            self.install_hotkeys()  # Freigabe wurde gerade erteilt
        return self.trusted

    @objc.python_method
    def install_hotkeys(self):
        for m in self.monitors:
            NSEvent.removeMonitor_(m)
        self.monitors = []
        handlers = {"hotkey_focus": self.write_here, "hotkey_screenshot": self.take_screenshot,
                    "hotkey_send": self.submit, "hotkey_hide": self.toggle_visible,
                    "hotkey_settings": self.open_settings, "hotkey_move": self.move_to_cursor}
        self.hotkeys = []
        for key, _label in core.HOTKEY_NAMES:
            hk = parse_hotkey(self.cfg.get(key, ""))
            if hk:
                self.hotkeys.append((hk[0], hk[1], handlers[key]))

        def find(ev):
            flags = ev.modifierFlags() & MOD_MASK
            for need, match, fn in self.hotkeys:
                if flags == need and match(ev):
                    return fn
            return None

        def on_global(ev):
            fn = find(ev)
            if fn:
                fn()

        def on_local(ev):
            fn = find(ev)
            if fn:
                fn()
                return None  # Taste verschlucken
            return ev

        g = NSEvent.addGlobalMonitorForEventsMatchingMask_handler_(KEY_DOWN_MASK, on_global)
        loc = NSEvent.addLocalMonitorForEventsMatchingMask_handler_(KEY_DOWN_MASK, on_local)
        self.monitors = [m for m in (g, loc) if m is not None]
        if not self.trusted and not self.tv.string().strip():
            self.set_text("Hotkeys brauchen die Freigabe: Systemeinstellungen → Datenschutz → Bedienungshilfen")

    # ---------- Fokus / Position ----------
    @objc.python_method
    def focus(self):
        if not self.visible:
            self.panel.orderFrontRegardless()
            self.visible = True
        NSApp.activateIgnoringOtherApps_(True)
        self.panel.makeKeyAndOrderFront_(None)
        self.panel.makeFirstResponder_(self.tv)

    @objc.python_method
    def write_here(self):
        self.focus()
        n = len(self.tv.string())
        if self.showing_answer and not self.busy:
            self.tv.setSelectedRange_((0, n))
        else:
            self.tv.setSelectedRange_((n, 0))

    @objc.python_method
    def remember_position(self):
        f = self.panel.frame()
        self.cfg["overlay_x"] = f.origin.x
        self.cfg["overlay_top"] = f.origin.y + f.size.height
        core.update_config(overlay_x=self.cfg["overlay_x"], overlay_top=self.cfg["overlay_top"])
        self.cfg_mtime = self._mtime()

    @objc.python_method
    def move_to_cursor(self):
        pt = NSEvent.mouseLocation()
        f = self.panel.frame()
        vf = NSScreen.mainScreen().visibleFrame()
        for s in NSScreen.screens():
            sf = s.frame()
            if sf.origin.x <= pt.x <= sf.origin.x + sf.size.width and sf.origin.y <= pt.y <= sf.origin.y + sf.size.height:
                vf = s.visibleFrame()
        x = min(max(pt.x + 8, vf.origin.x), vf.origin.x + vf.size.width - f.size.width)
        top = max(min(pt.y - 8, vf.origin.y + vf.size.height), vf.origin.y + f.size.height)
        if not self.visible:
            self.panel.orderFrontRegardless()
            self.visible = True
        self.panel.setFrameTopLeftPoint_((x, top))
        self.remember_position()

    @objc.python_method
    def reset_position(self):
        vf = NSScreen.mainScreen().visibleFrame()
        self.panel.setFrameTopLeftPoint_((vf.origin.x + 80, vf.origin.y + vf.size.height - 40))
        self.cfg.pop("overlay_x", None)
        self.cfg.pop("overlay_top", None)
        core.update_config(overlay_x=None, overlay_top=None)
        self.cfg_mtime = self._mtime()

    @objc.python_method
    def ensure_on_screen(self):
        f = self.panel.frame()
        x0, y0, x1, y1, main_h = screen_union()
        left, top_from_top = f.origin.x, main_h - (f.origin.y + f.size.height)
        if left > x1 - 20 or left < x0 - 200 or top_from_top > y1 - 20 or top_from_top < y0 - 100:
            self.reset_position()

    @objc.python_method
    def toggle_visible(self):
        if self.visible:
            self.panel.orderOut_(None)
            self.visible = False
        else:
            self.panel.orderFrontRegardless()
            self.visible = True

    # ---------- Screenshot ----------
    @objc.python_method
    def mouse_rect(self, w, h):
        """Rechteck (oben-links-Koordinaten) um die Maus, an den Bildschirmrand angepasst."""
        x0, y0, x1, y1, main_h = screen_union()
        pt = NSEvent.mouseLocation()
        mx, my = pt.x, main_h - pt.y
        w, h = min(w, x1 - x0), min(h, y1 - y0)
        left = min(max(mx - w / 2, x0), x1 - w)
        top = min(max(my - h / 2, y0), y1 - h)
        return int(left), int(top), int(w), int(h)

    @objc.python_method
    def take_screenshot(self):
        if self.busy:
            return
        w = max(50, int(self.cfg.get("shot_w", 600)))
        h = max(50, int(self.cfg.get("shot_h", 400)))
        left, top, w, h = self.mouse_rect(w, h)
        path = os.path.join(tempfile.gettempdir(), f"aufgaben_shot_{os.getpid()}.png")
        try:
            os.remove(path)
        except OSError:
            pass
        old_alpha = self.panel.alphaValue()
        self.panel.setAlphaValue_(0.0)  # Overlay nicht mit aufnehmen
        self.panel.display()
        time.sleep(0.06)
        try:
            subprocess.run(["screencapture", "-x", "-t", "png", f"-R{left},{top},{w},{h}", path],
                           timeout=10, check=False)
        finally:
            self.panel.setAlphaValue_(old_alpha)
        try:
            with open(path, "rb") as f:
                data = f.read()
            os.remove(path)
        except OSError:
            data = b""
        if not data:
            self.set_text("[Screenshot fehlgeschlagen – Freigabe „Bildschirmaufnahme“ erteilen]")
            return
        self.image = data
        self.show_preview(data)
        self.showing_answer = False
        self.set_text(text_with_image_tag(self.tv.string()))
        self.update_marker()
        if self.cfg.get("shot_focus", True):
            self.write_here()

    @objc.python_method
    def show_preview(self, data):
        if not data or not self.cfg.get("preview", True):
            self.thumb.setImage_(None)
            self.thumb.setHidden_(True)
            self.thumb_label.setHidden_(True)
            self.fit()
            return
        nsdata = NSData.dataWithBytes_length_(data, len(data))
        img = NSImage.alloc().initWithData_(nsdata)
        rep = NSBitmapImageRep.imageRepWithData_(nsdata)
        self.thumb.setImage_(img)
        if rep is not None:
            self.thumb_label.setStringValue_(f"{rep.pixelsWide()}×{rep.pixelsHigh()} px")
        self.thumb.setHidden_(False)
        self.thumb_label.setHidden_(False)
        self.fit()

    @objc.python_method
    def preview_area(self, w, h, seconds=4):
        """Zeigt kurz einen roten Rahmen in Screenshot-Größe, der der Maus folgt."""
        if self._preview_panel is not None:
            self._preview_panel.orderOut_(None)
        p = NSPanel.alloc().initWithContentRect_styleMask_backing_defer_(
            NSMakeRect(0, 0, w, h), BORDERLESS | NONACTIVATING, NSBackingStoreBuffered, False)
        p.setOpaque_(False)
        p.setBackgroundColor_(NSColor.clearColor())
        p.setHasShadow_(False)
        p.setIgnoresMouseEvents_(True)
        p.setLevel_(26)
        p.setCollectionBehavior_((1 << 0) | (1 << 4) | (1 << 8))
        p.setContentView_(FrameView.alloc().initWithFrame_(NSMakeRect(0, 0, w, h)))
        p.orderFrontRegardless()
        self._preview_panel = p
        self._preview_until = time.time() + seconds
        self._preview_size = (w, h)
        self.movePreview_(None)

    def movePreview_(self, timer):
        p = self._preview_panel
        if p is None:
            return
        if time.time() > self._preview_until:
            p.orderOut_(None)
            self._preview_panel = None
            return
        w, h = self._preview_size
        left, top, w, h = self.mouse_rect(w, h)
        main_h = NSScreen.screens()[0].frame().size.height
        p.setFrame_display_(NSMakeRect(left, main_h - top - h, w, h), True)
        NSTimer.scheduledTimerWithTimeInterval_target_selector_userInfo_repeats_(1 / 30, self, "movePreview:",
                                                                                 None, False)

    def showArea_(self, sender):
        self.preview_area(max(50, int(self.cfg.get("shot_w", 600))), max(50, int(self.cfg.get("shot_h", 400))))

    # ---------- Automatische Farbe ----------
    def sample_(self, timer):
        c = self.cfg
        if not c.get("auto_color") or c.get("text_bg") or not self.visible or Quartz is None:
            return
        try:
            f = self.panel.frame()
            main_h = NSScreen.screens()[0].frame().size.height
            rect = Quartz.CGRectMake(f.origin.x, main_h - f.origin.y - f.size.height,
                                     max(f.size.width, 8), max(f.size.height, 8))
            img = Quartz.CGWindowListCreateImage(rect, Quartz.kCGWindowListOptionOnScreenBelowWindow,
                                                 self.panel.windowNumber(),
                                                 Quartz.kCGWindowImageNominalResolution)
            if img is None:
                return
            rep = NSBitmapImageRep.alloc().initWithCGImage_(img)
            pw, ph = rep.pixelsWide(), rep.pixelsHigh()
            srgb = NSColorSpace.sRGBColorSpace()
            tot, n = [0.0, 0.0, 0.0], 0
            for i in range(6):
                for j in range(4):
                    col = rep.colorAtX_y_(int((i + 0.5) * pw / 6), int((j + 0.5) * ph / 4))
                    col = col.colorUsingColorSpace_(srgb) if col is not None else None
                    if col is None:
                        continue
                    tot[0] += col.redComponent()
                    tot[1] += col.greenComponent()
                    tot[2] += col.blueComponent()
                    n += 1
            if not n:
                return
            rgb = tuple(int(v / n * 255) for v in tot)
            new = camo_color(rgb, c.get("auto_contrast", 12))
            old = self.auto_fg
            if old is None or max(abs(a - b) for a, b in zip(hex_rgb(new), hex_rgb(old))) > 4:
                self.auto_fg = new
                self.apply_style()
        except Exception:  # noqa: BLE001
            pass

    # ---------- Regelmäßig: Einstellungen, Freigaben, Bildschirm ----------
    def tick_(self, timer):
        m = self._mtime()
        if m != self.cfg_mtime:
            self.cfg_mtime = m
            pos = {k: self.cfg[k] for k in ("overlay_x", "overlay_top") if k in self.cfg}
            self.cfg = load_config()
            self.cfg.update(pos)
            req = self.cfg.pop("_request", None)
            if req:
                core.update_config(_request=None)
                self.cfg_mtime = self._mtime()
                self.handle_request(req)
            self.apply_style()
            self.install_hotkeys()
        if self.trusted is False:
            self.check_trust()
        if self.visible:
            self.ensure_on_screen()

    @objc.python_method
    def handle_request(self, req):
        if req.startswith("preview:"):
            try:
                _p, w, h = req.split(":")
                self.preview_area(int(w), int(h))
            except ValueError:
                pass
        elif req == "reset":
            self.reset_position()
        elif req == "update":
            self.checkUpdates_(None)

    # ---------- Menü ----------
    @objc.python_method
    def open_settings(self):
        subprocess.Popen([sys.executable, os.path.join(APP_DIR, "launcher.py"), "--settings"], cwd=APP_DIR)

    def openSettings_(self, sender):
        self.open_settings()

    def clearText_(self, sender):
        if not self.busy:
            self.image = None
            self.show_preview(None)
            self.showing_answer = False
            self.set_text("")
            self.update_marker()

    def resetPosition_(self, sender):
        self.reset_position()

    def toggleVisible_(self, sender):
        self.toggle_visible()

    def restoreInput_(self, sender):
        if self.last_input and not self.busy:
            self.showing_answer = False
            self.set_text(self.last_input)
            self.update_marker()

    def quitApp_(self, sender):
        NSApp.terminate_(None)

    def checkUpdates_(self, sender):
        if self.busy:
            return
        self.flash_force("Suche nach Updates …")

        def work():
            import updater
            try:
                info = updater.check(timeout=8)
                if not info:
                    AppHelper.callAfter(self.flash_force, f"Aktuell (Version {core.VERSION})")
                    return
                AppHelper.callAfter(self.flash_force, f"Update auf {info['tag']} wird installiert …")
                updater.apply(info)
                AppHelper.callAfter(self.restart_after_update)
            except Exception as e:  # noqa: BLE001
                AppHelper.callAfter(self.flash_force, f"Update fehlgeschlagen: {e}")
        threading.Thread(target=work, daemon=True).start()

    @objc.python_method
    def flash_force(self, msg):
        if not self.busy:
            self.showing_answer = False
            self.set_text(msg)

    @objc.python_method
    def restart_after_update(self):
        import launcher
        launcher.restart()
        NSApp.terminate_(None)

    @objc.python_method
    def set_text(self, s):
        self.tv.setString_(s)
        self.apply_style()

    @objc.python_method
    def append(self, s):
        self.tv.textStorage().mutableString().appendString_(s)
        self.apply_style()

    # ---------- Anfrage ----------
    @objc.python_method
    def submit(self):
        if self.busy:
            return
        image = self.image
        prompt = strip_prompt(self.tv.string(), bool(image))
        if not prompt:
            return
        if not api_key_for(self.cfg):
            self.set_text("Kein Key – Rechtsklick auf H → Einstellungen")
            return
        self.last_input = prompt
        self.image = None
        self.show_preview(None)
        self.busy = True
        self.showing_answer = True  # Antwort kommt in eigener Schrift/Farbe
        self.set_marker("J")
        self.set_text("…")
        self._first_chunk = True
        threading.Thread(target=self.run_request, args=(prompt, image), daemon=True).start()

    @objc.python_method
    def emit(self, chunk):
        def ui():
            if self._first_chunk:
                self._first_chunk = False
                self.tv.setString_("")
            self.append(chunk)
        AppHelper.callAfter(ui)

    @objc.python_method
    def finish(self, error=None):
        def ui():
            self.busy = False
            self.set_marker("H")
            if error:
                if self._first_chunk:
                    self.showing_answer = False
                    self.set_text(self.last_input)
                    self.append(f"\n[{error}]")
                else:
                    self.append(f" [{error}]")
        AppHelper.callAfter(ui)

    @objc.python_method
    def run_request(self, prompt, image=None):
        try:
            stream_answer(self.cfg, prompt, self.emit, image)
            self.finish()
        except AnswerError as e:
            self.finish(str(e))
        except Exception as e:  # noqa: BLE001
            self.finish(f"Fehler: {e}")


def main():
    global ctrl
    app = NSApplication.sharedApplication()
    app.setActivationPolicy_(1)  # kein Dock-Symbol
    ctrl = Controller.alloc().init()
    if "--selftest" in sys.argv:  # für die automatische Prüfung: kurz starten, Zustand ausgeben, beenden
        def report():
            ctrl.set_text("Selbsttest")
            ctrl.apply_style()
            ctrl.preview_area(300, 200, 1)
            ctrl.toggle_visible()
            ctrl.toggle_visible()
            ctrl.move_to_cursor()
            ctrl.reset_position()
            f = ctrl.panel.frame()
            print(f"SELFTEST OK frame={int(f.size.width)}x{int(f.size.height)} hotkeys={len(ctrl.hotkeys)} "
                  f"monitors={len(ctrl.monitors)} quartz={Quartz is not None} "
                  f"parse={[parse_hotkey(s) is not None for s in ('cmd+alt+h', 'numbersign', 'f8', 'xyz')]}",
                  flush=True)
            NSApp.terminate_(None)
        AppHelper.callLater(2.0, report)
    AppHelper.runEventLoop()


if __name__ == "__main__":
    main()
