"""Jersey graphics (RGBA, 60 px/cm). Crest, sportswear mark and sleeve patch are ORIGINAL stand-in
designs – not reproductions of any federation, brand or tournament trademark.

usage: python3 -I decals.py out_dir
"""
import math
import os
import sys

from PIL import Image, ImageDraw, ImageFont

OUT = sys.argv[1]
PPC = 60  # pixels per cm
os.makedirs(OUT, exist_ok=True)
FONT_BOLD = "/usr/share/fonts/opentype/inter/Inter-ExtraBold.otf"
FONT_SEMI = "/usr/share/fonts/opentype/inter/Inter-SemiBold.otf"
WHITE = (246, 244, 240, 255)
GOLD = (206, 166, 82, 255)
RED = (176, 22, 38, 255)
GREEN = (24, 120, 92, 255)


def canvas(w_cm, h_cm):
    return Image.new("RGBA", (int(w_cm * PPC), int(h_cm * PPC)), (0, 0, 0, 0))


def font(path, px):
    return ImageFont.truetype(path, int(px))


# ------------------------------------------------------------------ "7" glyph (modern, thin slab)
def seven(h_cm, stroke_ratio=0.135, pad=0.3):
    w_cm = h_cm * 0.6
    im = canvas(w_cm + 2 * pad, h_cm + 2 * pad)
    d = ImageDraw.Draw(im)
    P = lambda x, y: ((x + pad) * PPC, (y + pad) * PPC)  # noqa: E731
    t = h_cm * stroke_ratio
    d.polygon([P(0, 0), P(w_cm, 0), P(w_cm, t * 0.95), P(0.02 * w_cm, t * 0.95)], fill=WHITE)  # top bar
    # diagonal stem
    xt, xb = w_cm, w_cm * 0.30
    d.polygon([P(xt - t * 1.05, t * 0.9), P(xt, t * 0.9), P(xb + t * 0.55, h_cm), P(xb - t * 0.55, h_cm)], fill=WHITE)
    return im


# ------------------------------------------------------------------ original crest
def crest(h_cm=6.5):
    w_cm = h_cm * 0.80
    im = canvas(w_cm, h_cm)
    d = ImageDraw.Draw(im)
    W, H = im.size

    def shield(inset):
        pts = []
        x0, x1, y0 = inset, W - inset, inset
        yb = H - inset
        pts += [(x0, y0 + 0.08 * H), (W * 0.5, y0), (x1, y0 + 0.08 * H), (x1, H * 0.55)]
        for k in range(1, 20):  # curved lower sides to the tip
            a = k / 20
            pts.append((x1 - (x1 - W / 2) * a ** 1.5, H * 0.55 + (yb - H * 0.55) * math.sin(a * math.pi / 2)))
        pts.append((W / 2, yb))
        for k in range(19, 0, -1):
            a = k / 20
            pts.append((x0 + (W / 2 - x0) * a ** 1.5, H * 0.55 + (yb - H * 0.55) * math.sin(a * math.pi / 2)))
        pts.append((x0, H * 0.55))
        return pts

    d.polygon(shield(0), fill=WHITE)
    d.polygon(shield(0.07 * W), fill=RED)
    d.polygon(shield(0.13 * W), fill=WHITE)
    d.polygon(shield(0.17 * W), fill=RED)
    # diagonal white sash + green pin-stripe
    sash = [(0.17 * W, 0.62 * H), (0.17 * W, 0.47 * H), (0.83 * W, 0.20 * H), (0.83 * W, 0.35 * H)]
    d.polygon(sash, fill=WHITE)
    d.line([(0.20 * W, 0.555 * H), (0.80 * W, 0.29 * H)], fill=GREEN, width=max(2, int(0.02 * W)))
    # star
    cx, cy, R = 0.5 * W, 0.72 * H, 0.12 * W
    star = []
    for k in range(10):
        r = R if k % 2 == 0 else R * 0.42
        a = -math.pi / 2 + k * math.pi / 5
        star.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    d.polygon(star, fill=WHITE)
    # band of initials at the top
    f = font(FONT_BOLD, 0.11 * H)
    d.text((W / 2, 0.15 * H), "S N", font=f, fill=WHITE, anchor="mm")
    return im


# ------------------------------------------------------------------ original sportswear mark
def sport_mark(w_cm=5.2):
    h_cm = w_cm * 0.55
    im = canvas(w_cm, h_cm)
    d = ImageDraw.Draw(im)
    W, H = im.size
    # two forward-leaning blades
    for k, s in enumerate((0.0, 0.30)):
        x0 = s * W
        d.polygon([(x0 + 0.05 * W, H * 0.95), (x0 + 0.33 * W, H * 0.05), (x0 + 0.52 * W, H * 0.05),
                   (x0 + 0.24 * W, H * 0.95)], fill=WHITE)
    d.ellipse([0.86 * W, 0.70 * H, 0.98 * W, 0.92 * H], fill=WHITE)
    return im


def match_text(w_cm=7.0):
    im = canvas(w_cm, 1.9)
    d = ImageDraw.Draw(im)
    W, H = im.size
    f = font(FONT_SEMI, 0.42 * PPC)
    for i, line in enumerate(("PORTUGAL / UZBEQUISTÃO", "23 JUNHO 2026", "HOUSTON")):
        d.text((W / 2, (0.32 + 0.6 * i) * PPC), line, font=f, fill=GOLD, anchor="mm")
    return im


NAME_MID = 0.36  # vertical position (fraction of canvas) of the middle letter's centre


def name_arc(text="RONALDO", letter_h=7.0, radius=70.0):
    w_cm, h_cm = 46.0, letter_h + 7.0
    im = canvas(w_cm, h_cm)
    W, H = im.size
    f = font(FONT_BOLD, letter_h * PPC * 1.36)
    # measure glyph advances (condensed 82%)
    widths = []
    for ch in text:
        g = Image.new("L", (int(letter_h * PPC * 2), int(letter_h * PPC * 2)), 0)
        ImageDraw.Draw(g).text((0, 0), ch, font=f, fill=255)
        bb = g.getbbox()
        widths.append((bb[2] - bb[0]) * 0.82)
    track = 0.55 * PPC
    total = sum(widths) + track * (len(text) - 1)
    R = radius * PPC
    cx, cy = W / 2, NAME_MID * H + R  # circle centre below -> arc bulges upwards
    s = -total / 2
    for ch, w in zip(text, widths):
        mid = s + w / 2
        ang = mid / R
        g = Image.new("RGBA", (int(w + 40), int(letter_h * PPC * 1.6)), (0, 0, 0, 0))
        gd = ImageDraw.Draw(g)
        tmp = Image.new("RGBA", (int(letter_h * PPC * 2), int(letter_h * PPC * 2)), (0, 0, 0, 0))
        ImageDraw.Draw(tmp).text((0, 0), ch, font=f, fill=WHITE)
        tmp = tmp.crop(tmp.getbbox())
        tmp = tmp.resize((int(tmp.width * 0.82), int(letter_h * PPC)), Image.LANCZOS)
        g = tmp.rotate(-math.degrees(ang), resample=Image.BICUBIC, expand=True)
        px = cx + R * math.sin(ang)
        py = cy - R * math.cos(ang)
        im.alpha_composite(g, (int(px - g.width / 2), int(py - g.height / 2)))
        s += w + track
        del gd
    return im


def sleeve_patch():
    im = canvas(4.4, 5.6)
    d = ImageDraw.Draw(im)
    W, H = im.size
    d.rounded_rectangle([0, 0, W - 1, H - 1], radius=0.7 * PPC, fill=WHITE)
    d.rounded_rectangle([0.25 * PPC, 0.25 * PPC, W - 0.25 * PPC, H - 0.25 * PPC], radius=0.5 * PPC,
                        outline=(30, 30, 34, 255), width=int(0.06 * PPC))
    cx, cy, R = W / 2, 0.36 * H, 0.9 * PPC
    star = []
    for k in range(10):
        r = R if k % 2 == 0 else R * 0.45
        a = -math.pi / 2 + k * math.pi / 5
        star.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    d.polygon(star, fill=GOLD)
    f = font(FONT_BOLD, 0.95 * PPC)
    d.text((W / 2, 0.72 * H), "2026", font=f, fill=(30, 30, 34, 255), anchor="mm")
    return im


items = {
    "num7_front": seven(13.0),
    "num7_back": seven(28.0),
    "crest": crest(6.5),
    "sport_mark": sport_mark(3.6),
    "match_text": match_text(),
    "name_back": name_arc(),
    "sleeve_patch": sleeve_patch(),
}
for k, im in items.items():
    im.save(os.path.join(OUT, k + ".png"))
    print(k, im.size, "cm:", round(im.width / PPC, 2), "x", round(im.height / PPC, 2))
