"""Gemeinsamer Kern für Windows und Mac: Einstellungen, KI-Anfragen, Hotkey-Namen."""

import base64
import json
import os
import sys

from version import VERSION  # noqa: F401  (wird von anderen Modulen importiert)

CONFIG_PATH = os.path.join(os.path.expanduser("~"), ".aufgaben_loeser.json")
IS_MAC = sys.platform == "darwin"
IS_WIN = sys.platform.startswith("win")

PROVIDERS = ["Gemini (gratis)", "Claude"]
GEMINI_MODELS = ["auto", "gemini-3.5-flash-lite", "gemini-3.1-flash-lite", "gemini-3.5-flash",
                 "gemini-3.6-flash", "gemini-3.7-flash", "gemini-3.8-flash", "gemini-4-hydrogen", "gemini-helium"]
MODELS = ["claude-opus-5-5", "claude-sonnet-5-5", "claude-haiku-5-5", "claude-fable-5-2"]
EFFORTS = ["low", "medium", "high", "xhigh", "max"]

_MOD = "cmd" if IS_MAC else "ctrl"

DEFAULTS = {
    "provider": "Gemini (gratis)",
    "gemini_key": "",
    "gemini_model": "auto",
    "api_key": "",
    "model": "claude-haiku-5-5",
    "effort": "low",
    "system_prompt": (
        "Du bekommst eine Aufgabe oder einen Text. Gib direkt die Lösung bzw. "
        "die angefragte Antwort aus – ohne Einleitung, ohne Markdown-Formatierung, "
        "als schlichten Text. Antworte in der Sprache der Aufgabe."
    ),
    "font_family": "Helvetica" if IS_MAC else "Segoe UI",
    "font_size": 12 if IS_MAC else 9,
    "fg": "#000000",
    "opacity": 1.0,
    "hotkey_focus": f"{_MOD}+alt+h",
    "hotkey_screenshot": f"{_MOD}+alt+s",
    "hotkey_send": f"{_MOD}+alt+return",
    "hotkey_hide": f"{_MOD}+alt+i",
    "hotkey_settings": f"{_MOD}+alt+e",
    "hotkey_move": f"{_MOD}+alt+m",
    "bold": False,
    "italic": False,
    "answer_fg": "",
    "answer_font_size": 0,
    "text_bg": "",
    "handle_color": "#000000",
    "handle_size": 12 if IS_MAC else 10,
    "text_width": 420,
    "preview": True,
    "preview_w": 240,
    "auto_color": False,
    "auto_contrast": 12,
    "shot_w": 600,
    "shot_h": 400,
    "shot_focus": True,
    "auto_update": True,
}

HOTKEY_NAMES = [  # (Config-Schlüssel, Beschriftung)
    ("hotkey_focus", "Direkt ins Feld schreiben"),
    ("hotkey_screenshot", "Screenshot"),
    ("hotkey_send", "Abschicken"),
    ("hotkey_hide", "Ein-/Ausblenden"),
    ("hotkey_settings", "Einstellungen öffnen"),
    ("hotkey_move", "Feld zur Maus verschieben"),
]

IMG_TAG = "[Bild]"
IMG_PROMPT = "Löse die Aufgabe bzw. beantworte die Frage, die auf dem Bild zu sehen ist."
HINT_PREFIXES = ("Rechtsklick auf H", "Kein Key", "Hotkey belegt", "[Screenshot", "Update", "Aktuell",
                 "Hotkeys brauchen")

# ---------------------------------------------------------------- Hotkey-Namen
MOD_TOKENS = ("ctrl", "alt", "shift", "win", "cmd")
SPECIAL_KEYS = ("return", "enter", "space", "tab", "escape", "esc", "backspace", "delete", "insert",
                "home", "end", "prior", "next", "left", "up", "right", "down", "print", "pause")
# Tk-Tastennamen für Sonderzeichen -> Zeichen (z. B. "ctrl+numbersign" = Strg+#)
SYMS = {"numbersign": "#", "plus": "+", "minus": "-", "comma": ",", "period": ".", "slash": "/",
        "backslash": "\\", "asterisk": "*", "less": "<", "greater": ">", "equal": "=", "semicolon": ";",
        "apostrophe": "'", "quoteright": "'", "quoteleft": "`", "grave": "`", "bracketleft": "[",
        "bracketright": "]", "asciicircum": "^", "dollar": "$", "percent": "%", "ampersand": "&",
        "parenleft": "(", "parenright": ")", "question": "?", "exclam": "!", "at": "@", "colon": ":",
        "quotedbl": '"', "underscore": "_", "bar": "|", "braceleft": "{", "braceright": "}",
        "asciitilde": "~", "ssharp": "ß", "adiaeresis": "ä", "odiaeresis": "ö", "udiaeresis": "ü",
        "section": "§", "degree": "°"}
MODIFIER_KEYS = {"control_l", "control_r", "shift_l", "shift_r", "alt_l", "alt_r", "win_l", "win_r",
                 "super_l", "super_r", "meta_l", "meta_r", "caps_lock", "num_lock", "scroll_lock",
                 "iso_level3_shift", "option_l", "option_r", "command_l", "command_r"}


def split_hotkey(text):
    """'ctrl+alt+h' -> (set der Modifier, Taste) oder None, wenn ungültig."""
    parts = [p.strip().lower() for p in (text or "").split("+") if p.strip()]
    mods, key = set(), None
    for p in parts:
        if p in MOD_TOKENS:
            mods.add("cmd" if p == "win" and IS_MAC else p)
        elif key is None:
            key = p
        else:
            return None
    if key is None:
        return None
    ok = (key in SPECIAL_KEYS or key in SYMS or len(key) == 1
          or (key[0] == "f" and key[1:].isdigit() and 1 <= int(key[1:]) <= 24))
    return (mods, key) if ok else None


def key_char(key):
    """Taste aus split_hotkey -> Zeichen (für Buchstaben/Zahlen/Sonderzeichen) oder None."""
    if key in SYMS:
        return SYMS[key]
    if len(key) == 1:
        return key
    return None


# ---------------------------------------------------------------- Einstellungen
def load_config():
    cfg = dict(DEFAULTS)
    try:
        with open(CONFIG_PATH, encoding="utf-8") as f:
            cfg.update(json.load(f))
    except (OSError, ValueError):
        pass
    return cfg


def save_config(cfg):
    """Speichert die Einstellungen. Gibt eine Fehlermeldung zurück oder None."""
    try:
        tmp = CONFIG_PATH + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(cfg, f, indent=2, ensure_ascii=False)
        os.replace(tmp, CONFIG_PATH)
        try:
            os.chmod(CONFIG_PATH, 0o600)  # enthält die API-Keys
        except OSError:
            pass
        return None
    except OSError as e:
        return str(e)


def update_config(**changes):
    """Nur einzelne Werte ändern, den Rest der Datei unverändert lassen."""
    cur = load_config()
    for k, v in changes.items():
        if v is None:
            cur.pop(k, None)
        else:
            cur[k] = v
    save_config(cur)
    return cur


def api_key_for(cfg):
    if cfg.get("provider", "").startswith("Gemini"):
        return cfg.get("gemini_key") or os.environ.get("GEMINI_API_KEY", "")
    return cfg.get("api_key") or os.environ.get("ANTHROPIC_API_KEY", "")


def hex_rgb(color):
    try:
        h = color.lstrip("#")
        return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))
    except (ValueError, AttributeError, IndexError):
        return (0, 0, 0)


def camo_color(rgb, contrast_percent):
    """Fast gleiche Farbe wie der Hintergrund, nur um contrast_percent % heller/dunkler."""
    delta = int(255 * max(0, min(100, int(contrast_percent))) / 100)
    lum = 0.299 * rgb[0] + 0.587 * rgb[1] + 0.114 * rgb[2]
    sign = -1 if lum >= 128 else 1
    r, g, b = (max(0, min(255, int(ch) + sign * delta)) for ch in rgb[:3])
    return f"#{r:02x}{g:02x}{b:02x}"


def strip_prompt(text, has_image):
    """Text aus dem Feld -> Anfrage (entfernt [Bild]-Markierung, Standardfrage bei reinem Bild)."""
    prompt = (text or "").strip()
    if prompt.startswith(IMG_TAG):
        prompt = prompt[len(IMG_TAG):].strip()
    if has_image and not prompt:
        prompt = IMG_PROMPT
    return prompt


def text_with_image_tag(current):
    content = (current or "").strip()
    if content.startswith(IMG_TAG):
        content = content[len(IMG_TAG):].strip()
    if content.startswith(HINT_PREFIXES):
        content = ""
    return IMG_TAG + (" " + content if content else "")


# ---------------------------------------------------------------- Anfragen
class AnswerError(Exception):
    pass


def stream_answer(cfg, prompt, emit, image=None):
    """Schickt die Aufgabe ab und ruft emit(textstück) für jedes Stück der Antwort auf."""
    if cfg.get("provider", "").startswith("Gemini"):
        _stream_gemini(cfg, prompt, emit, image)
    else:
        _stream_claude(cfg, prompt, emit, image)


def _stream_gemini(cfg, prompt, emit, image=None):
    try:
        from google import genai
        from google.genai import types as genai_types
    except ImportError as e:
        raise AnswerError("Gemini-Paket fehlt – bitte neu installieren") from e
    key = cfg.get("gemini_key") or os.environ.get("GEMINI_API_KEY", "")
    client = genai.Client(api_key=key, http_options=genai_types.HttpOptions(timeout=20000))
    config = genai_types.GenerateContentConfig(
        system_instruction=cfg["system_prompt"],
        max_output_tokens=4000,
        thinking_config=genai_types.ThinkingConfig(thinking_level="low"),
    )
    chosen = cfg.get("gemini_model", "auto")
    models = [m for m in GEMINI_MODELS if m != "auto"]
    if chosen and chosen != "auto":
        models = [chosen] + [m for m in models if m != chosen]
    contents = prompt
    if image:
        contents = [genai_types.Part.from_bytes(data=image, mime_type="image/png"), prompt]
    last = "Keine Antwort erhalten"
    for model in models:
        got = False
        try:
            for chunk in client.models.generate_content_stream(model=model, contents=contents, config=config):
                if chunk.text:
                    got = True
                    emit(chunk.text)
            if got:
                return
            last = "Leere Antwort"
        except genai.errors.APIError as e:
            code = getattr(e, "code", "?")
            if code in (400, 401, 403) and "key" in str(e).lower():
                raise AnswerError("Gemini-Key ungültig") from e
            if got:
                raise AnswerError(f"abgebrochen ({code})") from e
            last = {429: "Gratis-Limit für heute erreicht",
                    503: "Gemini überlastet – nochmal versuchen"}.get(code, f"Gemini-Fehler {code}")
        except Exception as e:  # noqa: BLE001  z. B. Zeitüberschreitung
            if got:
                raise AnswerError("abgebrochen") from e
            last = f"Fehler: {e}"
    raise AnswerError(last)


def _stream_claude(cfg, prompt, emit, image=None):
    import anthropic
    key = cfg.get("api_key") or os.environ.get("ANTHROPIC_API_KEY", "")
    client = anthropic.Anthropic(api_key=key)
    content = prompt
    if image:
        content = [
            {"type": "image", "source": {"type": "base64", "media_type": "image/png",
                                         "data": base64.b64encode(image).decode()}},
            {"type": "text", "text": prompt},
        ]
    kwargs = dict(
        model=cfg["model"],
        max_tokens=4000,
        system=cfg["system_prompt"],
        messages=[{"role": "user", "content": content}],
        output_config={"effort": cfg["effort"]},
    )
    try:
        if cfg["model"] != "claude-haiku-5-5":
            kwargs["betas"] = ["server-side-fallback-2026-07-01"]
            kwargs["fallbacks"] = "default"
            ctx = client.beta.messages.stream(**kwargs)
        else:
            ctx = client.messages.stream(**kwargs)
        with ctx as stream:
            for text in stream.text_stream:
                emit(text)
            final = stream.get_final_message()
        if final.stop_reason == "refusal":
            raise AnswerError("abgelehnt")
    except anthropic.AuthenticationError as e:
        raise AnswerError("Claude-Key ungültig") from e
    except anthropic.RateLimitError as e:
        raise AnswerError("zu viele Anfragen") from e
    except anthropic.APIStatusError as e:
        raise AnswerError(f"API-Fehler {e.status_code}") from e
    except anthropic.APIConnectionError as e:
        raise AnswerError("keine Verbindung") from e
