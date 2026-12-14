#!/usr/bin/env python3
"""Compare three LCD push strategies on the real panel.

The 10ms loop can issue several small pushes per frame, and every push costs
six command transactions before a single pixel moves. This measures what that
overhead is worth under three strategies:

    current   every dirty rect pushed on its own          (today)
    coalesce  rects unioned into one box, one push/frame   (fixed cost in the
                                                            inline budget)
    window    rects pushed separately, but CASET/PASET
              skipped when the address window repeats      (cheaper push)
    both      coalesced *and* window-cached - the union box
              repeats frame to frame, so the cache hits

Window caching only pays when the *same* rect is pushed twice running, so run
it both ways and compare:

    --rects 1   one widget redrawing          -> window cache hits every frame
    --rects 4   four widgets taking turns     -> window changes every push

Must run with the LCD free - stop the service first:

    sudo systemctl stop mod-ala-pi-stomp
    SDL_VIDEODRIVER=dummy python tools/bench_push_modes.py
    sudo systemctl start mod-ala-pi-stomp
"""
import argparse
import os
import re
import statistics
import sys
import time
from pathlib import Path

# tools/ lands on sys.path[0], not the repo root, so `import uilib` would find
# the venv's installed copy and bench the packaged driver instead of this tree.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import pygame  # noqa: E402

pygame.init()
pygame.display.set_mode((1, 1))

from uilib.box import Box  # noqa: E402
import uilib.lcd_ili9341 as lcd_mod  # noqa: E402

IRQ_OF_INTEREST = re.compile(r"spi|dmac", re.I)


def irq_counts():
    """Summed SPI and DMA interrupt counts across all CPUs."""
    total = {"spi": 0, "dmac": 0}
    try:
        with open("/proc/interrupts") as f:
            next(f)
            for line in f:
                if not IRQ_OF_INTEREST.search(line):
                    continue
                key = "spi" if re.search(r"spi", line, re.I) else "dmac"
                total[key] += sum(int(x) for x in line.split()[1:] if x.isdigit())
    except OSError:
        pass
    return total


def ctxt_switches():
    n = 0
    try:
        with open("/proc/self/status") as f:
            for line in f:
                if line.startswith(("voluntary_ctxt", "nonvoluntary_ctxt")):
                    n += int(line.split()[1])
    except OSError:
        pass
    return n


class CountingOs:
    """Stands in for the `os` the driver module uses, counting writes."""

    def __init__(self):
        self.calls = 0
        self.bytes = 0

    def write(self, fd, data):
        self.calls += 1
        self.bytes += len(data)
        return os.write(fd, data)

    def __getattr__(self, name):
        return getattr(os, name)


def make_window_cached_block(original, lcd):
    """_block with CASET/PASET suppressed when the address window repeats.

    The panel keeps its window until it is changed, and RAMWR rewinds the
    pointer to the window origin - so an identical rect needs the data write
    alone. `original` is the bound method taken off the instance: __init__
    does `self.disp._block = self._block_fast`, so patching the class would
    miss an already-constructed display.
    """
    last: dict[str, tuple[int, int, int, int] | None] = {"win": None}

    def _block(x0, y0, x1, y1, data=None):
        if data is None:
            last["win"] = None
            return original(x0, y0, x1, y1, data)

        win = (x0, y0, x1, y1)
        if win != last["win"]:
            last["win"] = win
            return original(x0, y0, x1, y1, data)

        disp = lcd.disp
        spi_dev = disp.spi_device
        spi = spi_dev.spi
        cs = spi_dev.chip_select
        dc = disp.dc_pin
        fd = spi._spi._spi.handle
        osmod = lcd_mod.os

        while not spi.try_lock():
            time.sleep(0)
        try:
            spi.configure(baudrate=spi_dev.baudrate, polarity=spi_dev.polarity,
                          phase=spi_dev.phase)
            if cs:
                cs.value = spi_dev.cs_active_value
            dc.value = 0
            osmod.write(fd, bytes([disp._RAM_WRITE]))
            dc.value = 1
            mv = memoryview(data)
            for i in range(0, len(data), lcd_mod.SPIDEV_BUFSIZ):
                osmod.write(fd, mv[i: i + lcd_mod.SPIDEV_BUFSIZ])
        finally:
            if cs:
                cs.value = not spi_dev.cs_active_value
            spi.unlock()

    return _block


def union(boxes):
    u = boxes[0]
    for b in boxes[1:]:
        u = u.union(b)
    return u


def run(mode, lcd, surf, rects, frames, period):
    stock = lcd.disp._block
    if mode in ("window", "both"):
        lcd.disp._block = make_window_cached_block(stock, lcd)

    counter = CountingOs()
    lcd_mod.os = counter

    pushes = [union(rects)] if mode in ("coalesce", "both") else rects

    for _ in range(3):                       # warm up, settle the window
        for b in pushes:
            lcd.update(surf, b)

    counter.calls = counter.bytes = 0
    irq0, ctx0 = irq_counts(), ctxt_switches()
    per_frame = []
    t_start = time.perf_counter()

    for i in range(frames):
        t0 = time.perf_counter_ns()
        for b in pushes:
            lcd.update(surf, b)
        per_frame.append((time.perf_counter_ns() - t0) / 1e6)
        due = t_start + (i + 1) * period
        slack = due - time.perf_counter()
        if slack > 0:
            time.sleep(slack)

    elapsed = time.perf_counter() - t_start
    irq1, ctx1 = irq_counts(), ctxt_switches()

    lcd_mod.os = os
    lcd.disp._block = stock

    return {
        "mode": mode,
        "ms_med": statistics.median(per_frame),
        "ms_max": max(per_frame),
        "writes_s": counter.calls / elapsed,
        "kb_s": counter.bytes / 1024 / elapsed,
        "spi_s": (irq1["spi"] - irq0["spi"]) / elapsed,
        "dma_s": (irq1["dmac"] - irq0["dmac"]) / elapsed,
        "ctx_s": (ctx1 - ctx0) / elapsed,
    }


def main():
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--rects", type=int, default=4, help="dirty widgets per frame")
    p.add_argument("--w", type=int, default=64, help="widget width px")
    p.add_argument("--h", type=int, default=18, help="widget height px")
    p.add_argument("--frames", type=int, default=400)
    p.add_argument("--fps", type=float, default=100.0, help="loop rate to simulate")
    p.add_argument("--baud", type=int, default=66_666_667,
               help="requested clock; pistompcore asks for this, "
                    "which the Pi 5 rounds to 50MHz")
    args = p.parse_args()

    try:
        import board
        import digitalio
    except ImportError as e:
        sys.exit(f"needs the device libraries ({e}); run this on the pi-Stomp")

    lcd = lcd_mod.LcdIli9341(
        board.SPI(),
        digitalio.DigitalInOut(board.CE0),
        digitalio.DigitalInOut(board.D6),
        digitalio.DigitalInOut(board.D5),
        args.baud,
        True,
    )

    # Opaque XRGB, as PanelStack's root is. An SRCALPHA source would take SDL's
    # alpha blitter in update() and swamp what we are trying to measure.
    surf = pygame.Surface((320, 240), depth=32, masks=(0xFF0000, 0xFF00, 0xFF, 0))
    for y in range(240):
        pygame.draw.line(surf, (y, 255 - y, (y * 3) % 256), (0, y), (319, y))

    rects = []
    for i in range(args.rects):
        x = 8 + (i % 4) * (args.w + 8)
        y = 8 + (i // 4) * (args.h + 8)
        rects.append(Box(x, y, min(x + args.w, 320), min(y + args.h, 240)))

    print(f"{args.rects} rect(s) of {args.w}x{args.h}, {args.frames} frames "
          f"at {args.fps:g}Hz, {args.baud/1e6:.1f}MHz requested -> "
          f"{lcd.baudrate/1e6:.1f}MHz actual\n")
    print(f"{'mode':9} {'ms/frame':>9} {'max':>7} {'writes/s':>9} "
          f"{'KB/s':>8} {'spi irq/s':>10} {'dma irq/s':>10} {'ctxt/s':>8}")

    for mode in ("current", "coalesce", "window", "both"):
        r = run(mode, lcd, surf, rects, args.frames, 1.0 / args.fps)
        print(f"{r['mode']:9} {r['ms_med']:9.3f} {r['ms_max']:7.2f} "
              f"{r['writes_s']:9.0f} {r['kb_s']:8.1f} {r['spi_s']:10.0f} "
              f"{r['dma_s']:10.0f} {r['ctx_s']:8.0f}")

    print("\nwrites/s is the honest one: five of every six carry no pixels.")
    print("spi irq/s is system-wide, so keep other SPI traffic quiet while this runs.")


if __name__ == "__main__":
    main()
