"""Build the phone app icons from tools/icon-source.png (dev tool; needs Pillow).

The source has a dark vertical gradient behind the logo. We grow it to a square by
repeating its own edge pixels (so there's no visible seam), centre the logo, and leave
room around it so Android's round/squircle icon masks never cut it off.
Usage: python3 tools/make_icons.py
"""
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent
WEB = HERE.parent / "web"
LOGO_SHARE = 0.66  # logo height as a share of the icon


def square_icon(src):
    src = src.convert("RGB")
    w, h = src.size
    # Logo bounds: anything clearly brighter than the dark background.
    top, bottom = src.convert("L").point(lambda v: 255 if v > 60 else 0).getbbox()[1::2]
    size = max(w, round((bottom - top) / LOGO_SHARE))
    pad_top = size // 2 - (top + bottom) // 2
    pad_left = (size - w) // 2
    out = Image.new("RGB", (size, size))
    for y in range(size):
        sy = min(max(y - pad_top, 0), h - 1)       # repeat first/last row
        left, right = src.getpixel((0, sy)), src.getpixel((w - 1, sy))
        out.paste(left, (0, y, pad_left, y + 1))          # repeat edge column
        out.paste(right, (pad_left + w, y, size, y + 1))
        out.paste(src.crop((0, sy, w, sy + 1)), (pad_left, y))
    return out


def main():
    icon = square_icon(Image.open(HERE / "icon-source.png"))
    for name, px in (("icon-512.png", 512), ("icon-192.png", 192), ("apple-touch-icon.png", 180)):
        icon.resize((px, px), Image.LANCZOS).save(WEB / name, optimize=True)
        print("wrote", name)


if __name__ == "__main__":
    main()
