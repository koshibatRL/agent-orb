#!/usr/bin/env python3
"""Makes the README's pictures by drawing the program's own frames: --demo, and the film as it thins.

    python3 assets/record.py            needs Pillow and macOS (for Menlo)
"""
import functools
import importlib.machinery
import importlib.util
import re
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
_loader = importlib.machinery.SourceFileLoader("agent_orb", str(HERE.parent / "agent-orb"))
orb = importlib.util.module_from_spec(importlib.util.spec_from_loader("agent_orb", _loader))
sys.modules["agent_orb"] = orb
_loader.exec_module(orb)

COLS, ROWS, SIZE, LINE = 78, 36, 20, 1.2
FPS, FROM, SECONDS = 10, 17.5, 9     # ends while an agent waits
FONTS = [ImageFont.truetype("/System/Library/Fonts/Menlo.ttc", SIZE, index=i) for i in (0, 1)]
CELL_W, CELL_H = FONTS[0].getlength("M"), round(SIZE * LINE)
THEMES = {"dark": ((13, 17, 23), (230, 237, 243)), "light": ((255, 255, 255), (31, 35, 40))}   # GitHub's own pages


@functools.lru_cache(None)
def glyph(char, bold):
    mask = Image.new("L", (round(CELL_W) + 1, CELL_H))
    ImageDraw.Draw(mask).text((0, CELL_H * .04), char, font=FONTS[bold], fill=255)
    return mask


def paint(canvas, back, ink):
    """Rasterise a canvas the way a terminal shows it."""
    cols = canvas.cols
    image = Image.new("RGB", (round(cols * CELL_W), canvas.rows * CELL_H), back)
    draw = ImageDraw.Draw(image)
    for i, (char, style) in enumerate(zip(canvas.chars, canvas.styles)):
        if char == " " and "7m" not in style:
            continue
        x, y = round(i % cols * CELL_W), i // cols * CELL_H
        rgb = re.search(r"38;2;(\d+);(\d+);(\d+)", style)
        color = tuple(map(int, rgb.groups())) if rgb else ink
        if style == orb.DIM:
            color = tuple((3 * a + 2 * b) // 5 for a, b in zip(ink, back))
        if style == orb.BADGE:
            draw.rectangle((x, y, x + round(CELL_W), y + CELL_H - 1), fill=ink)
            color = back
        image.paste(color, (x, y), glyph(char, style in (orb.BOLD, orb.BADGE)))
    return image


def frames(theme):
    view = orb.View(dark=theme == "dark")
    view.fit(COLS, ROWS, CELL_H / CELL_W)
    world, spin, demo, clock = orb.World(), orb.Spin(), orb.Demo(0.0), 0.0
    for k in range(round((FROM + SECONDS) * FPS)):
        clock = k / FPS
        for event, live in demo.pull(clock):
            world.feed(event, clock if live else None)
        now = demo.now(clock)
        world.step(now, clock)
        waiting = world.waiting(now)
        spin.step(1 / FPS, world.working(now), waiting[0].site if waiting else None)
        if clock >= FROM:
            yield view.draw(world, now, clock, spin.angle)


def demo(theme):
    """The loop closes through an empty page; the file starts on a full frame."""
    back = THEMES[theme][0]
    shots = [ImageOps.expand(paint(canvas, *THEMES[theme]), (0, 0, 0, CELL_H), back) for canvas in frames(theme)]
    empty = Image.new("RGB", shots[0].size, back)
    for k, strength in ((-2, .65), (-1, .3), (0, .3), (1, .65)):
        shots[k] = Image.blend(empty, shots[k], strength)
    save(shots[2:] + shots[:2], "demo-%s.webp" % theme)


def film(theme):
    """Five spheres, from a full film to bare silicon."""
    size, rows, steps = 26, 12, range(300, -1, -75)
    sphere = orb.Orb(size, rows, orb.Relief(), orb.Wave())
    canvas = orb.Canvas(size * len(steps), rows + 3)
    palette = orb.film_palette(dark=theme == "dark")
    for k, nm in enumerate(steps):
        canvas.paste(k * size, 0, size, *sphere.draw(palette, nm, .6, 0, [], 0))
        text = "%d nm" % nm
        canvas.put(k * size + (size - len(text)) // 2, rows + 1, orb.cells(text), orb.DIM)
    save([paint(canvas, *THEMES[theme])], "film-%s.webp" % theme)


def save(shots, name):
    out = HERE / name
    more = dict(save_all=True, append_images=shots[1:], duration=round(1000 / FPS), loop=0) if len(shots) > 1 else {}
    shots[0].save(out, lossless=True, method=4, **more)
    print(name, shots[0].size, len(shots), "frames", "%.2f MB" % (out.stat().st_size / 1e6))


def main():
    for theme in sys.argv[1:] or THEMES:
        film(theme)
        demo(theme)


if __name__ == "__main__":
    main()
