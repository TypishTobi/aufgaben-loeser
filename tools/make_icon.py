"""Erzeugt die Programm-Symbole (app/icon.png, app/icon.ico, installer/mac/icon.icns)."""

import os

from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def draw(size):
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    r = size // 5
    d.rounded_rectangle((0, 0, size - 1, size - 1), radius=r, fill=(32, 36, 44, 255))
    font = None
    for name in ("segoeuib.ttf", "arialbd.ttf", "Arial Bold.ttf", "DejaVuSans-Bold.ttf"):
        try:
            font = ImageFont.truetype(name, int(size * 0.66))
            break
        except OSError:
            continue
    font = font or ImageFont.load_default()
    box = d.textbbox((0, 0), "H", font=font)
    w, h = box[2] - box[0], box[3] - box[1]
    d.text(((size - w) / 2 - box[0], (size - h) / 2 - box[1]), "H", font=font, fill=(255, 255, 255, 255))
    return img


big = draw(1024)
big.resize((256, 256), Image.LANCZOS).save(os.path.join(ROOT, "app", "icon.png"))
big.save(os.path.join(ROOT, "app", "icon.ico"), sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
os.makedirs(os.path.join(ROOT, "installer", "mac"), exist_ok=True)
try:
    big.save(os.path.join(ROOT, "installer", "mac", "icon.icns"))
except Exception as e:  # noqa: BLE001
    print("icns nicht erzeugt:", e)
print("Symbole erzeugt")
