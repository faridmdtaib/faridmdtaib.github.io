"""
Jana video Tazkirah Harian untuk Status WhatsApp (1080x1920, MP4).

- 1 ayat sehari, berpusing daripada senarai STATUS di bawah
- Teks Arab + terjemahan Basmeih + bacaan Mishary Alafasy (api.alquran.cloud)
- Ilustrasi kartun stick man ikut tema ayat (dilukis dengan cairo)
Output: kalendar/status/tazkirah.mp4, tazkirah.png, status.json

Cara uji di komputer:  python status_video.py --ref 50:16 --out /tmp/ujian
"""
import argparse
import datetime as dt
import io
import json
import math
import os
import random
import subprocess
import sys
import tempfile

import cairocffi as cairo
import requests
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
FONTS = os.path.join(HERE, "..", "status", "fonts")
OUT = os.path.abspath(os.path.join(HERE, "..", "..", "kalendar", "status"))
MYT = dt.timezone(dt.timedelta(hours=8))
W, H = 1080, 1920

# (rujukan ayat, babak kartun, langit)  — langit: day | dawn | dusk | night
STATUS = [
    ("20:14", "solat", "day"), ("94:5", "sabar", "day"), ("2:186", "doa", "night"), ("33:41", "zikir", "dawn"),
    ("62:10", "kerja", "day"), ("2:153", "sabar", "dusk"), ("13:28", "zikir", "dusk"), ("14:7", "syukur", "day"),
    ("2:238", "solat", "day"), ("39:53", "taubat", "night"), ("50:16", "dekat", "night"), ("2:3", "sedekah", "day"),
    ("20:114", "baca", "night"), ("17:24", "ibubapa", "dusk"), ("40:60", "doa", "night"), ("94:6", "sabar", "dawn"),
    ("29:45", "solat", "dusk"), ("3:191", "zikir3", "night"), ("65:3", "kerja", "dawn"), ("2:152", "zikir", "day"),
    ("20:132", "keluarga", "dawn"), ("8:2", "baca", "day"), ("11:114", "solat", "dusk"), ("14:40", "doaanak", "night"),
    ("16:128", "jemaah", "day"), ("3:200", "sabar", "day"), ("30:17", "zikir", "dawn"), ("3:8", "doa", "night"),
    ("17:78", "solat", "dawn"), ("2:201", "doa", "dusk"), ("4:103", "solat", "day"), ("7:205", "zikir", "dawn"),
    ("2:45", "solat", "night"),
]

BULAN = ["Januari", "Februari", "Mac", "April", "Mei", "Jun", "Julai", "Ogos", "September", "Oktober", "November", "Disember"]
HARI = ["Isnin", "Selasa", "Rabu", "Khamis", "Jumaat", "Sabtu", "Ahad"]
HBULAN = ["Muharram", "Safar", "Rabiulawal", "Rabiulakhir", "Jamadilawal", "Jamadilakhir", "Rejab", "Syaaban", "Ramadan", "Syawal", "Zulkaedah", "Zulhijjah"]

INK = (0.11, 0.16, 0.14)
GOLD = (0.79, 0.64, 0.29)
GREEN = (0.05, 0.48, 0.30)


# ============================================================== stick man
POSES = {  # titik relatif pinggul (0,0), unit = u; y ke bawah; tanah di y=3
    "stand": dict(head=(0, -4.3), neck=(0, -3.1), le=(-0.9, -1.8), lh=(-1.1, -0.3), re=(0.9, -1.8), rh=(1.1, -0.3), lk=(-0.3, 1.5), lf=(-0.6, 3), rk=(0.3, 1.5), rf=(0.6, 3)),
    "qiyam": dict(head=(0, -4.3), neck=(0, -3.1), le=(-0.9, -1.9), lh=(0.25, -2.2), re=(0.9, -1.9), rh=(-0.25, -2.0), lk=(-0.25, 1.5), lf=(-0.45, 3), rk=(0.25, 1.5), rf=(0.45, 3)),
    "doa": dict(head=(0, -4.3), neck=(0, -3.1), le=(-1.1, -2.3), lh=(-0.8, -3.4), re=(1.1, -2.3), rh=(0.8, -3.4), lk=(-0.25, 1.5), lf=(-0.45, 3), rk=(0.25, 1.5), rf=(0.45, 3)),
    "chest": dict(head=(0, -4.3), neck=(0, -3.1), le=(-0.9, -1.8), lh=(-1.1, -0.3), re=(0.9, -2.0), rh=(0.1, -2.3), lk=(-0.3, 1.5), lf=(-0.6, 3), rk=(0.3, 1.5), rf=(0.6, 3)),
    "open": dict(head=(0, -4.3), neck=(0, -3.1), le=(-1.4, -3.1), lh=(-2.4, -3.9), re=(1.4, -3.1), rh=(2.4, -3.9), lk=(-0.35, 1.5), lf=(-0.7, 3), rk=(0.35, 1.5), rf=(0.7, 3)),
    "ruku": dict(head=(3.9, -0.6), neck=(2.8, -0.6), le=(2.5, 0.6), lh=(1.0, 1.4), re=(2.6, 0.6), rh=(1.1, 1.5), lk=(0, 1.5), lf=(0, 3), rk=(0.1, 1.5), rf=(0.1, 3)),
    "sujud": dict(hip=(0.2, 1.1), head=(2.9, 2.05), neck=(2.0, 2.0), le=(1.7, 2.5), lh=(2.2, 3), re=(1.8, 2.5), rh=(2.3, 3), lk=(1.1, 3), lf=(-0.7, 3), rk=(1.2, 3), rf=(-0.6, 3)),
    "sit": dict(hip=(0, 2.1), head=(0.2, -2.1), neck=(0.1, -0.9), le=(0.6, 0.5), lh=(1.3, 1.9), re=(0.7, 0.5), rh=(1.4, 2.0), lk=(1.5, 2.9), lf=(-0.4, 3), rk=(1.6, 3), rf=(-0.3, 3)),
    "sitdoa": dict(hip=(0, 2.1), head=(0.2, -2.1), neck=(0.1, -0.9), le=(1.0, 0.1), lh=(1.3, -1.0), re=(1.1, 0.2), rh=(1.5, -0.9), lk=(1.5, 2.9), lf=(-0.4, 3), rk=(1.6, 3), rf=(-0.3, 3)),
    "tasbih": dict(hip=(0, 2.1), head=(0.2, -2.1), neck=(0.1, -0.9), le=(0.7, 0.4), lh=(1.2, 1.5), re=(0.9, 0.2), rh=(1.6, 0.9), lk=(1.5, 2.9), lf=(-0.4, 3), rk=(1.6, 3), rf=(-0.3, 3)),
    "read": dict(hip=(0, 2.1), head=(0.5, -2.0), neck=(0.3, -0.9), le=(0.9, 0.4), lh=(1.8, 0.3), re=(1.0, 0.5), rh=(1.9, 0.5), lk=(1.5, 2.9), lf=(-0.4, 3), rk=(1.6, 3), rf=(-0.3, 3)),
    "walk": dict(head=(0.2, -4.3), neck=(0.1, -3.1), le=(-0.7, -1.9), lh=(-1.3, -0.8), re=(0.8, -1.8), rh=(1.3, -0.6), lk=(-0.5, 1.5), lf=(-1.2, 3), rk=(0.6, 1.4), rf=(1.0, 3)),
    "climb": dict(head=(0.5, -4.1), neck=(0.3, -3.0), le=(-0.4, -1.8), lh=(-1.0, -0.8), re=(1.1, -2.0), rh=(1.9, -1.4), lk=(-0.4, 1.6), lf=(-1.0, 3), rk=(0.9, 1.0), rf=(1.3, 2.2)),
    "give": dict(head=(0, -4.3), neck=(0, -3.1), le=(-0.9, -1.8), lh=(-1.1, -0.3), re=(1.2, -2.3), rh=(2.4, -2.0), lk=(-0.3, 1.5), lf=(-0.6, 3), rk=(0.3, 1.5), rf=(0.6, 3)),
    "lie": dict(hip=(0, 2.6), head=(-4.3, 2.0), neck=(-3.1, 2.4), le=(-2.0, 1.6), lh=(-0.9, 1.9), re=(-2.0, 2.9), rh=(-0.8, 2.8), lk=(1.5, 2.2), lf=(3.0, 2.7), rk=(1.5, 2.8), rf=(3.0, 2.95)),
    "cane": dict(head=(0.5, -3.9), neck=(0.35, -2.8), le=(-0.5, -1.7), lh=(-0.9, -0.4), re=(1.0, -1.7), rh=(1.6, -0.6), lk=(-0.2, 1.5), lf=(-0.5, 3), rk=(0.4, 1.5), rf=(0.6, 3)),
    "hold": dict(head=(0, -4.3), neck=(0, -3.1), le=(-0.9, -1.8), lh=(-1.1, -0.3), re=(1.0, -1.6), rh=(1.8, -0.6), lk=(-0.3, 1.5), lf=(-0.6, 3), rk=(0.3, 1.5), rf=(0.6, 3)),
}


def man(c, x, ground, pose, u=22, col=INK, flip=False, cap=False):
    p = dict(POSES[pose])
    hip = p.pop("hip", (0, 0))
    f = -1 if flip else 1
    pt = lambda k: (x + f * p[k][0] * u, ground + (p[k][1] - 3) * u) if k != "hip" else (x + f * hip[0] * u, ground + (hip[1] - 3) * u)
    c.set_source_rgb(*col)
    c.set_line_width(u * 0.42)
    c.set_line_cap(cairo.LINE_CAP_ROUND)
    c.set_line_join(cairo.LINE_JOIN_ROUND)
    for chain in (("neck", "hip"), ("neck", "le", "lh"), ("neck", "re", "rh"), ("hip", "lk", "lf"), ("hip", "rk", "rf")):
        c.move_to(*pt(chain[0]))
        for k in chain[1:]:
            c.line_to(*pt(k))
        c.stroke()
    hx, hy = pt("head")
    c.arc(hx, hy, u * 0.95, 0, 2 * math.pi)
    c.fill()
    if cap:  # kopiah
        c.set_source_rgb(1, 1, 1)
        c.rectangle(hx - u * 0.75, hy - u * 0.95, u * 1.5, u * 0.45)
        c.fill()
    return pt


# ============================================================== prop
def sky(c, w, h, kind, bodies=True):
    g = cairo.LinearGradient(0, 0, 0, h)
    cols = {"day": ((0.78, 0.9, 0.98), (0.95, 0.98, 1)), "dawn": ((0.98, 0.82, 0.62), (1, 0.95, 0.86)),
            "dusk": ((0.55, 0.45, 0.72), (0.98, 0.72, 0.55)), "night": ((0.07, 0.13, 0.28), (0.18, 0.27, 0.47))}[kind]
    g.add_color_stop_rgb(0, *cols[0])
    g.add_color_stop_rgb(1, *cols[1])
    c.set_source(g)
    c.rectangle(0, 0, w, h)
    c.fill()
    rnd = random.Random(7)
    if not bodies:
        return
    if kind == "night":
        c.set_source_rgb(1, 0.97, 0.85)
        for _ in range(40):
            c.arc(rnd.uniform(0, w), rnd.uniform(0, h * 0.55), rnd.uniform(1.2, 3.2), 0, 2 * math.pi)
            c.fill()
        moon(c, w * 0.8, h * 0.18, 48)
    elif kind == "day":
        sun(c, w * 0.82, h * 0.17, 52)
        cloud(c, w * 0.22, h * 0.15, 1.0)
    elif kind == "dawn":
        sun(c, w * 0.75, h * 0.62, 70, half=True)
    else:
        sun(c, w * 0.2, h * 0.6, 64, col=(1, 0.62, 0.35), half=True)


def sun(c, x, y, r, col=(1, 0.8, 0.25), half=False):
    c.set_source_rgba(*col, 0.35)
    c.arc(x, y, r * 1.5, 0, 2 * math.pi)
    c.fill()
    c.set_source_rgb(*col)
    c.arc(x, y, r, 0, 2 * math.pi)
    c.fill()


def moon(c, x, y, r):
    c.set_source_rgb(1, 0.93, 0.6)
    c.arc(x, y, r, 0, 2 * math.pi)
    c.fill()
    c.set_source_rgb(0.08, 0.14, 0.3)
    c.arc(x + r * 0.45, y - r * 0.2, r * 0.85, 0, 2 * math.pi)
    c.fill()


def cloud(c, x, y, s, col=(1, 1, 1)):
    c.set_source_rgb(*col)
    for dx, dy, r in ((0, 0, 34), (38, -14, 42), (80, 0, 32), (40, 12, 34)):
        c.arc(x + dx * s, y + dy * s, r * s, 0, 2 * math.pi)
        c.fill()


def ground(c, w, h, gy, col=(0.55, 0.78, 0.45)):
    c.set_source_rgb(*col)
    c.rectangle(0, gy, w, h - gy)
    c.fill()


def mat(c, x, gy, wd, col=GREEN):
    c.set_source_rgb(*col)
    c.rectangle(x, gy - 6, wd, 12)
    c.fill()
    c.set_source_rgb(*GOLD)
    c.rectangle(x + 6, gy - 2, wd - 12, 4)
    c.fill()


def mosque(c, x, gy, s=1.0, col=(1, 1, 1)):
    c.set_source_rgb(*col)
    c.rectangle(x - 90 * s, gy - 120 * s, 180 * s, 120 * s)
    c.fill()
    c.arc(x, gy - 120 * s, 70 * s, math.pi, 2 * math.pi)
    c.fill()
    c.rectangle(x + 110 * s, gy - 230 * s, 26 * s, 230 * s)
    c.fill()
    c.move_to(x + 105 * s, gy - 230 * s)
    c.line_to(x + 123 * s, gy - 272 * s)
    c.line_to(x + 141 * s, gy - 230 * s)
    c.fill()
    c.set_source_rgb(*GOLD)
    c.arc(x, gy - 200 * s, 8 * s, 0, 2 * math.pi)
    c.fill()
    c.set_source_rgba(*INK, 0.55)
    c.rectangle(x - 22 * s, gy - 70 * s, 44 * s, 70 * s)
    c.fill()


def rays(c, x, y, n=9, length=520, col=(1, 0.9, 0.55)):
    for i in range(n):
        a = math.pi / 2 + (i - (n - 1) / 2) * 0.12
        c.set_source_rgba(*col, 0.22)
        c.move_to(x, y)
        c.line_to(x + math.cos(a - 0.04) * length, y + math.sin(a - 0.04) * length)
        c.line_to(x + math.cos(a + 0.04) * length, y + math.sin(a + 0.04) * length)
        c.close_path()
        c.fill()


def heart(c, x, y, s, col=(0.9, 0.3, 0.35), glow=True):
    if glow:
        c.set_source_rgba(1, 0.85, 0.4, 0.35)
        c.arc(x, y, s * 2.2, 0, 2 * math.pi)
        c.fill()
    c.set_source_rgb(*col)
    c.move_to(x, y + s)
    c.curve_to(x - s * 1.6, y - s * 0.2, x - s * 0.8, y - s * 1.5, x, y - s * 0.6)
    c.curve_to(x + s * 0.8, y - s * 1.5, x + s * 1.6, y - s * 0.2, x, y + s)
    c.fill()


def plant(c, x, gy, s=1.0):
    c.set_source_rgb(0.2, 0.55, 0.25)
    c.set_line_width(8 * s)
    c.move_to(x, gy)
    c.curve_to(x - 10 * s, gy - 60 * s, x + 10 * s, gy - 110 * s, x, gy - 170 * s)
    c.stroke()
    for dy, side in ((60, -1), (100, 1), (140, -1), (170, 1)):
        c.save()
        c.translate(x, gy - dy * s)
        c.scale(side, 1)
        c.move_to(0, 0)
        c.curve_to(30 * s, -30 * s, 70 * s, -20 * s, 80 * s, -5 * s)
        c.curve_to(60 * s, 15 * s, 25 * s, 15 * s, 0, 0)
        c.fill()
        c.restore()
    c.set_source_rgb(0.55, 0.35, 0.2)
    c.rectangle(x - 45 * s, gy - 10 * s, 90 * s, 50 * s)
    c.fill()


def rain(c, x, y, wd):
    c.set_source_rgba(0.3, 0.55, 0.9, 0.8)
    c.set_line_width(5)
    for i in range(10):
        xx = x + i * wd / 10
        for j in range(3):
            yy = y + 30 + j * 55 + (i % 2) * 25
            c.move_to(xx, yy)
            c.line_to(xx - 8, yy + 24)
            c.stroke()


def book(c, x, y, s=1.0, open_=True):
    c.set_source_rgb(*GREEN)
    c.move_to(x - 50 * s, y)
    c.line_to(x, y + 12 * s)
    c.line_to(x + 50 * s, y)
    c.line_to(x + 50 * s, y - 36 * s)
    c.line_to(x, y - 24 * s)
    c.line_to(x - 50 * s, y - 36 * s)
    c.close_path()
    c.fill()
    c.set_source_rgb(1, 1, 1)
    c.move_to(x - 44 * s, y - 6 * s)
    c.line_to(x - 3 * s, y + 4 * s)
    c.line_to(x - 3 * s, y - 24 * s)
    c.line_to(x - 44 * s, y - 32 * s)
    c.close_path()
    c.fill()
    c.move_to(x + 44 * s, y - 6 * s)
    c.line_to(x + 3 * s, y + 4 * s)
    c.line_to(x + 3 * s, y - 24 * s)
    c.line_to(x + 44 * s, y - 32 * s)
    c.close_path()
    c.fill()


def coin(c, x, y, r=16):
    c.set_source_rgb(0.95, 0.75, 0.2)
    c.arc(x, y, r, 0, 2 * math.pi)
    c.fill()
    c.set_source_rgb(0.75, 0.55, 0.1)
    c.set_line_width(3)
    c.arc(x, y, r * 0.65, 0, 2 * math.pi)
    c.stroke()


def beads(c, x, y, r=28):
    c.set_source_rgb(0.55, 0.32, 0.15)
    for i in range(18):
        a = i / 18 * 2 * math.pi
        c.arc(x + math.cos(a) * r, y + math.sin(a) * r * 1.2, 5, 0, 2 * math.pi)
        c.fill()


def building(c, x, gy, wd, ht, col=(0.93, 0.93, 0.96)):
    c.set_source_rgb(*col)
    c.rectangle(x, gy - ht, wd, ht)
    c.fill()
    c.set_source_rgba(*INK, 0.35)
    for r in range(int(ht // 50)):
        for k in range(int(wd // 40)):
            c.rectangle(x + 12 + k * 40, gy - ht + 18 + r * 50, 20, 24)
            c.fill()


def house(c, x, gy, s=1.0):
    c.set_source_rgb(1, 0.97, 0.9)
    c.rectangle(x - 90 * s, gy - 120 * s, 180 * s, 120 * s)
    c.fill()
    c.set_source_rgb(0.75, 0.3, 0.25)
    c.move_to(x - 110 * s, gy - 115 * s)
    c.line_to(x, gy - 200 * s)
    c.line_to(x + 110 * s, gy - 115 * s)
    c.close_path()
    c.fill()
    c.set_source_rgba(*INK, 0.5)
    c.rectangle(x - 20 * s, gy - 70 * s, 40 * s, 70 * s)
    c.fill()


def bag(c, x, y, u):
    c.set_source_rgb(0.75, 0.35, 0.25)
    c.rectangle(x - u * 1.6, y - u * 0.2, u * 1.3, u * 1.6)
    c.fill()


# ============================================================== babak
def scene(kind, skyk, w=960, h=760):
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)
    c = cairo.Context(surf)
    sky(c, w, h, skyk, bodies=kind not in ("sabar",))
    gy = h - 120
    night = skyk == "night"
    gcol = (0.25, 0.4, 0.3) if night else (0.58, 0.8, 0.48)
    mcol = (0.85, 0.88, 0.95) if night else (1, 1, 1)
    inkc = (0.96, 0.96, 0.92) if night else INK
    if kind == "solat":
        ground(c, w, h, gy, gcol)
        mosque(c, w - 170, gy, 1.0, mcol)
        mat(c, 50, gy, 640)
        man(c, 140, gy, "qiyam", 26, inkc, cap=True)
        man(c, 320, gy, "ruku", 26, inkc, cap=True)
        man(c, 520, gy, "sujud", 26, inkc, cap=True)
    elif kind == "jemaah":
        ground(c, w, h, gy, gcol)
        mosque(c, w / 2, gy - 40, 1.2, mcol)
        mat(c, 60, gy, w - 120)
        for i in range(5):
            man(c, 140 + i * 170, gy, "qiyam", 24, inkc, cap=True)
    elif kind == "keluarga":
        ground(c, w, h, gy, gcol)
        house(c, w - 170, gy, 1.1)
        mat(c, 70, gy, 520)
        man(c, 200, gy, "qiyam", 28, inkc, cap=True)
        man(c, 420, gy, "qiyam", 18, inkc, cap=True)
    elif kind in ("doa", "doaanak"):
        ground(c, w, h, gy, gcol)
        rays(c, w / 2, -40, length=gy + 60)
        mat(c, w / 2 - 190, gy, 380)
        if kind == "doa":
            man(c, w / 2, gy, "doa", 30, inkc, cap=True)
        else:
            man(c, w / 2 - 80, gy, "doa", 30, inkc, cap=True)
            man(c, w / 2 + 110, gy, "doa", 19, inkc, cap=True)
    elif kind == "zikir":
        ground(c, w, h, gy, gcol)
        mat(c, 250, gy, 420)
        p = man(c, 430, gy, "tasbih", 30, inkc, cap=True)
        beads(c, *p("rh"), 22)
        mosque(c, 130, gy, 0.6, mcol)
    elif kind == "zikir3":
        ground(c, w, h, gy, gcol)
        man(c, 150, gy, "stand", 24, inkc)
        man(c, 420, gy, "sitdoa", 24, inkc)
        man(c, 760, gy, "lie", 24, inkc)
    elif kind == "sabar":
        c.set_source_rgb(*gcol)
        c.move_to(0, h)
        c.line_to(0, gy + 40)
        c.curve_to(w * 0.35, gy + 20, w * 0.6, gy - 260, w, gy - 330)
        c.line_to(w, h)
        c.close_path()
        c.fill()
        c.set_source_rgb(0.95, 0.85, 0.5)
        c.set_line_width(26)
        c.move_to(40, gy + 80)
        c.curve_to(w * 0.35, gy + 60, w * 0.6, gy - 220, w - 60, gy - 300)
        c.stroke()
        sun(c, w - 110, gy - 390, 60)
        cloud(c, w - 240, gy - 380, 1.1)
        p = man(c, w * 0.42, gy - 30, "climb", 26, inkc)
        bag(c, *p("neck"), 26)
    elif kind == "syukur":
        ground(c, w, h, gy, gcol)
        cloud(c, 530, 110, 1.4, (0.82, 0.86, 0.95))
        rain(c, 540, 150, 240)
        plant(c, 650, gy, 1.2)
        man(c, 300, gy, "open", 30, inkc)
    elif kind == "kerja":
        ground(c, w, h, gy, gcol)
        mosque(c, 150, gy, 0.75, mcol)
        building(c, 640, gy, 130, 300)
        building(c, 790, gy, 130, 220, (0.88, 0.92, 0.98))
        c.set_source_rgb(0.9, 0.82, 0.6)
        c.rectangle(0, gy + 30, w, 36)
        c.fill()
        p = man(c, 430, gy + 20, "walk", 28, inkc, cap=True)
        bag(c, *p("rh"), 18)
    elif kind == "taubat":
        ground(c, w, h, gy, gcol)
        rays(c, w / 2 + 40, -60, n=11, length=gy + 80)
        mat(c, w / 2 - 200, gy, 400)
        man(c, w / 2 - 40, gy, "sitdoa", 30, inkc, cap=True)
        heart(c, w / 2 + 120, gy - 200, 26)
    elif kind == "dekat":
        ground(c, w, h, gy, gcol)
        for r, a in ((260, 0.10), (180, 0.14), (110, 0.2)):
            c.set_source_rgba(1, 0.9, 0.55, a)
            c.arc(w / 2, gy - 190, r, 0, 2 * math.pi)
            c.fill()
        p = man(c, w / 2, gy, "chest", 32, inkc, cap=True)
        hx, hy = p("rh")
        heart(c, hx + 8, hy + 8, 18, glow=False)
    elif kind == "sedekah":
        ground(c, w, h, gy, gcol)
        house(c, w - 140, gy, 0.8)
        p = man(c, 300, gy, "give", 30, inkc, cap=True)
        coin(c, *p("rh"), 18)
        man(c, 560, gy, "sitdoa", 24, inkc, flip=True)
        heart(c, 430, gy - 250, 20)
    elif kind == "baca":
        ground(c, w, h, gy, (0.55, 0.35, 0.22) if night else (0.85, 0.72, 0.55))
        if night:
            c.set_source_rgba(1, 0.85, 0.5, 0.35)
            c.arc(w / 2 + 60, gy - 150, 230, 0, 2 * math.pi)
            c.fill()
        mat(c, w / 2 - 250, gy, 500)
        p = man(c, w / 2 - 80, gy, "read", 32, inkc, cap=True)
        x, y = p("rh")
        c.set_source_rgb(0.5, 0.3, 0.15)
        c.set_line_width(10)
        c.move_to(x - 20, gy)
        c.line_to(x + 60, y + 10)
        c.move_to(x + 100, gy)
        c.line_to(x + 20, y + 10)
        c.stroke()
        book(c, x + 40, y + 8, 1.3)
    elif kind == "ibubapa":
        ground(c, w, h, gy, gcol)
        house(c, w - 160, gy, 1.0)
        p = man(c, 300, gy, "cane", 28, inkc)
        lx, ly = p("lh")
        c.set_source_rgb(0.45, 0.3, 0.2)
        c.set_line_width(8)
        c.move_to(lx, ly)
        c.line_to(lx - 14, gy)
        c.stroke()
        man(c, 470, gy, "hold", 20, inkc, flip=True)
        heart(c, 390, gy - 230, 22)
    return surf


def surf_to_pil(surf):
    buf = io.BytesIO()
    surf.write_to_png(buf)
    buf.seek(0)
    return Image.open(buf).convert("RGBA")


# ============================================================== teks
def font(name, size, bold=True):
    if name == "ar":
        return ImageFont.truetype(os.path.join(FONTS, "Amiri-Bold.ttf" if bold else "Amiri-Regular.ttf"), size, layout_engine=ImageFont.Layout.RAQM)
    f = ImageFont.truetype(os.path.join(FONTS, "PlusJakartaSans-VF.ttf"), size)
    try:
        f.set_variation_by_name("ExtraBold" if bold == "x" else "Bold" if bold else "Medium")
    except Exception:
        pass
    return f


MARKS = set(chr(c) for c in range(0x06D6, 0x06EE)) | {"\u06DD", "\u06DE", "\u06E9"}


def wrap(d, text, f, maxw, rtl=False):
    words, lines, cur = [], [], ""
    for wd in text.split():  # tanda waqaf (ۚ ۖ ۗ ...) kekal bersama perkataan sebelumnya
        if words and all(ch in MARKS for ch in wd):
            words[-1] += " " + wd
        else:
            words.append(wd)
    kw = dict(direction="rtl", language="ar") if rtl else {}
    for wd in words:
        t = (cur + " " + wd).strip()
        if d.textlength(t, font=f, **kw) <= maxw or not cur:
            cur = t
        else:
            lines.append(cur)
            cur = wd
    if cur:
        lines.append(cur)
    return lines


def fit(d, text, kind, maxw, maxh, sizes, lh, rtl=False, bold=True):
    for s in sizes:
        f = font(kind, s, bold)
        lines = wrap(d, text, f, maxw, rtl)
        if len(lines) * s * lh <= maxh:
            return f, lines, s
    return f, lines, s


def render(info, date, path):
    img = Image.new("RGB", (W, H))
    # latar hijau-emas (warna app)
    top, bot = (9, 61, 38), (16, 122, 78)
    dr = ImageDraw.Draw(img)
    for y in range(H):
        t = y / H
        dr.line([(0, y), (W, y)], fill=tuple(int(top[i] + (bot[i] - top[i]) * t) for i in range(3)))
    d = ImageDraw.Draw(img, "RGBA")
    # kepala
    hdate = info.get("hijri", "")
    d.text((W / 2, 110), "TAZKIRAH HARIAN", font=font("la", 40, "x"), fill=(255, 214, 107), anchor="mm")
    d.text((W / 2, 170), f"{HARI[date.weekday()]}, {date.day} {BULAN[date.month - 1]} {date.year}" + (f"  ·  {hdate}" if hdate else ""),
           font=font("la", 32, False), fill=(235, 245, 240), anchor="mm")
    # ilustrasi
    art = surf_to_pil(scene(info["scene"], info["sky"]))
    mask = Image.new("L", art.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, art.size[0] - 1, art.size[1] - 1], 46, fill=255)
    ax, ay = (W - art.size[0]) // 2, 230
    d.rounded_rectangle([ax - 8, ay - 8, ax + art.size[0] + 8, ay + art.size[1] + 8], 54, fill=(255, 214, 107, 255))
    img.paste(art, (ax, ay), mask)
    # ukur dahulu, kemudian letak blok teks di tengah ruang antara ilustrasi dan kaki
    top, bottom = ay + art.size[1] + 50, H - 190
    fa, la, sa = fit(d, info["ar"], "ar", W - 140, 330, [76, 68, 60, 54, 48, 42, 38], 1.75, rtl=True)
    har = len(la) * int(sa * 1.75)
    ms = info["ms"].strip().strip('"“”\'').strip()
    fm, lm, sm = fit(d, "“" + ms + "”", "la", W - 150, bottom - top - har - 140, [44, 40, 37, 34, 31, 28, 26, 24], 1.45, bold=False)
    hms = len(lm) * int(sm * 1.45)
    total = har + 24 + hms + 36 + 66
    y = top + max(0, (bottom - top - total) // 2)
    for ln in la:
        d.text((W / 2, y + sa * 0.85), ln, font=fa, fill=(255, 255, 255), anchor="mm", direction="rtl", language="ar")
        y += int(sa * 1.75)
    y += 24
    for ln in lm:
        d.text((W / 2, y), ln, font=fm, fill=(235, 245, 240), anchor="ma")
        y += int(sm * 1.45)
    y += 36
    ref = f"Surah {info['surah']} · {info['ref']}"
    fr = font("la", 34, True)
    tw = d.textlength(ref, font=fr)
    d.rounded_rectangle([W / 2 - tw / 2 - 30, y, W / 2 + tw / 2 + 30, y + 66], 33, outline=(255, 214, 107), width=3)
    d.text((W / 2, y + 33), ref, font=fr, fill=(255, 214, 107), anchor="mm")
    # kaki
    d.text((W / 2, H - 120), "Kalendar Malaysia", font=font("la", 32, True), fill=(255, 255, 255, 230), anchor="mm")
    d.text((W / 2, H - 76), "faridmdtaib.github.io/kalendar", font=font("la", 28, False), fill=(220, 240, 230, 200), anchor="mm")
    img.save(path)


# ============================================================== data & video
def hijri_str(date):
    try:
        from hijridate import Gregorian
        h = Gregorian.fromdate(date - dt.timedelta(days=1)).to_hijri()  # laras -1 hari seperti app
        return f"{h.day} {HBULAN[h.month - 1]} {h.year}H"
    except Exception:
        return ""


def fetch(ref):
    r = requests.get(f"https://api.alquran.cloud/v1/ayah/{ref}/editions/quran-uthmani,ms.basmeih,ar.alafasy", timeout=60)
    r.raise_for_status()
    ed = r.json()["data"]
    audio = ed[2].get("audio") or (ed[2].get("audioSecondary") or [None])[0]
    surah = {"Qaaf": "Qaf", "At-Talaaq": "At-Talaq", "Ash-Sharh": "Al-Insyirah"}.get(ed[0]["surah"]["englishName"], ed[0]["surah"]["englishName"])
    ar = ed[0]["text"].replace("\ufeff", "").strip()
    if ed[0]["numberInSurah"] == 1 and ar.startswith("بِسْمِ"):  # buang basmalah jika tercantum
        ar = ar.split(" ", 4)[-1]
    return {"ar": ar, "ms": ed[1]["text"].strip(), "audio": audio, "surah": surah}


def duration(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path], capture_output=True, text=True).stdout
    try:
        return float(out.strip())
    except ValueError:
        return 0.0


def make_video(png, mp3, mp4):
    dur = duration(mp3)
    loops = 1 if dur >= 12 else 2  # ayat pendek dibaca 2 kali
    total = min(58.0, dur * loops + 2.5)
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-loop", "1", "-framerate", "10", "-i", png,
           "-stream_loop", str(loops - 1), "-i", mp3,
           "-filter_complex", "[1:a]adelay=800|800,apad=pad_dur=2,afade=t=out:st=%.2f:d=1.2[a]" % max(0, total - 1.2),
           "-map", "0:v", "-map", "[a]", "-t", "%.2f" % total,
           "-c:v", "libx264", "-preset", "veryfast", "-tune", "stillimage", "-crf", "24", "-pix_fmt", "yuv420p", "-r", "10",
           "-c:a", "aac", "-b:a", "96k", "-movflags", "+faststart", mp4]
    subprocess.run(cmd, check=True)
    return total


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ref", help="paksa ayat tertentu (ujian)")
    ap.add_argument("--out", default=OUT)
    ap.add_argument("--date")
    ap.add_argument("--force", action="store_true", help="jana semula walaupun sudah ada untuk hari ini")
    a = ap.parse_args()
    date = dt.date.fromisoformat(a.date) if a.date else dt.datetime.now(MYT).date()
    os.makedirs(a.out, exist_ok=True)
    meta_path = os.path.join(a.out, "status.json")
    if not a.ref and not a.force:
        try:
            if json.load(open(meta_path)).get("date") == date.isoformat():
                print("Status hari ini sudah dijana")
                return
        except Exception:
            pass
    item = next((s for s in STATUS if s[0] == a.ref), None) if a.ref else STATUS[date.toordinal() % len(STATUS)]
    if not item:
        item = (a.ref, "doa", "night")
    ref, sc, sk = item
    info = fetch(ref)
    info.update(ref=ref, scene=sc, sky=sk, hijri=hijri_str(date))
    png = os.path.join(a.out, "tazkirah.png")
    mp4 = os.path.join(a.out, "tazkirah.mp4")
    render(info, date, png)
    with tempfile.TemporaryDirectory() as td:
        mp3 = os.path.join(td, "a.mp3")
        with open(mp3, "wb") as f:
            f.write(requests.get(info["audio"], timeout=120).content)
        secs = make_video(png, mp3, mp4)
    json.dump({"date": date.isoformat(), "ref": ref, "surah": info["surah"], "ms": info["ms"], "ar": info["ar"],
               "seconds": round(secs, 1), "generated": dt.datetime.now(MYT).isoformat(timespec="minutes")},
              open(meta_path, "w"), ensure_ascii=False, indent=1)
    print(f"Status {date}: {info['surah']} {ref} ({sc}), {secs:.0f}s, {os.path.getsize(mp4) // 1024} KB")


if __name__ == "__main__":
    sys.exit(main())
