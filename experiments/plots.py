"""
Automated Visualization Module for BkSys WebSim Experiments (SPE-L01 Phase 2).

Reads experimental results (JSON summaries), converts/reports time units in
milliseconds (ms) and probabilities in percent (%), and exports charts with
95% confidence interval error bars to ``results/figures/``.

Backends (selected automatically):
1. Matplotlib (if installed)
2. PyCairo (if installed)
3. Pure-Python PNG renderer (stdlib ``zlib`` + ``struct``, zero external deps)
"""
from __future__ import annotations

import json
import logging
import math
import struct
import zlib
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("plots")

HAVE_MATPLOTLIB = False
try:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    HAVE_MATPLOTLIB = True
except ImportError:
    plt = None  # type: ignore[assignment]

HAVE_CAIRO = False
try:
    import cairo  # type: ignore[import-not-found]
    HAVE_CAIRO = True
except ImportError:
    cairo = None  # type: ignore[assignment]


PALETTE_RGB: List[Tuple[int, int, int]] = [
    (31, 119, 180),   # Blue
    (214, 39, 40),    # Red
    (44, 160, 44),    # Green
    (255, 127, 14),   # Orange
    (148, 103, 189),  # Purple
]


def _ascii_safe(text: str) -> str:
    return (
        text.replace("λ", "lambda")
        .replace("±", "+/-")
        .replace("∞", "inf")
        .replace("–", "-")
    )


# Compact 5x7 bitmap font (columns packed or 7 rows of 5-bit strings)
_FONT_5X7: Dict[str, Tuple[str, ...]] = {
    " ": ("00000", "00000", "00000", "00000", "00000", "00000", "00000"),
    "!": ("00100", "00100", "00100", "00100", "00100", "00000", "00100"),
    "&": ("01100", "10010", "10100", "01000", "10101", "10010", "01101"),
    "%": ("11001", "11010", "00010", "00100", "01000", "01011", "10011"),
    "(": ("00010", "00100", "01000", "01000", "01000", "00100", "00010"),
    ")": ("01000", "00100", "00010", "00010", "00010", "00100", "01000"),
    "+": ("00000", "00100", "00100", "11111", "00100", "00100", "00000"),
    ",": ("00000", "00000", "00000", "00000", "00110", "00100", "01000"),
    "-": ("00000", "00000", "00000", "11111", "00000", "00000", "00000"),
    ".": ("00000", "00000", "00000", "00000", "00000", "01100", "01100"),
    "/": ("00001", "00010", "00010", "00100", "01000", "01000", "10000"),
    ":": ("00000", "01100", "01100", "00000", "01100", "01100", "00000"),
    "=": ("00000", "00000", "11111", "00000", "11111", "00000", "00000"),
    "<": ("00010", "00100", "01000", "10000", "01000", "00100", "00010"),
    ">": ("01000", "00100", "00010", "00001", "00010", "00100", "01000"),
    "_": ("00000", "00000", "00000", "00000", "00000", "00000", "11111"),
    "0": ("01110", "10001", "10011", "10101", "11001", "10001", "01110"),
    "1": ("00100", "01100", "00100", "00100", "00100", "00100", "01110"),
    "2": ("01110", "10001", "00001", "00010", "00100", "01000", "11111"),
    "3": ("11110", "00001", "00001", "01110", "00001", "00001", "11110"),
    "4": ("00010", "00110", "01010", "10010", "11111", "00010", "00010"),
    "5": ("11111", "10000", "11110", "00001", "00001", "10001", "01110"),
    "6": ("00110", "01000", "10000", "11110", "10001", "10001", "01110"),
    "7": ("11111", "00001", "00010", "00100", "01000", "01000", "01000"),
    "8": ("01110", "10001", "10001", "01110", "10001", "10001", "01110"),
    "9": ("01110", "10001", "10001", "01111", "00001", "00010", "01100"),
    "A": ("01110", "10001", "10001", "11111", "10001", "10001", "10001"),
    "B": ("11110", "10001", "10001", "11110", "10001", "10001", "11110"),
    "C": ("01110", "10001", "10000", "10000", "10000", "10001", "01110"),
    "D": ("11100", "10010", "10001", "10001", "10001", "10010", "11100"),
    "E": ("11111", "10000", "10000", "11110", "10000", "10000", "11111"),
    "F": ("11111", "10000", "10000", "11110", "10000", "10000", "10000"),
    "G": ("01110", "10001", "10000", "10111", "10001", "10001", "01110"),
    "H": ("10001", "10001", "10001", "11111", "10001", "10001", "10001"),
    "I": ("01110", "00100", "00100", "00100", "00100", "00100", "01110"),
    "J": ("00111", "00010", "00010", "00010", "10010", "10010", "01100"),
    "K": ("10001", "10010", "10100", "11000", "10100", "10010", "10001"),
    "L": ("10000", "10000", "10000", "10000", "10000", "10000", "11111"),
    "M": ("10001", "11011", "10101", "10101", "10001", "10001", "10001"),
    "N": ("10001", "11001", "10101", "10011", "10001", "10001", "10001"),
    "O": ("01110", "10001", "10001", "10001", "10001", "10001", "01110"),
    "P": ("11110", "10001", "10001", "11110", "10000", "10000", "10000"),
    "Q": ("01110", "10001", "10001", "10001", "10101", "10010", "01101"),
    "R": ("11110", "10001", "10001", "11110", "10100", "10010", "10001"),
    "S": ("01111", "10000", "10000", "01110", "00001", "00001", "11110"),
    "T": ("11111", "00100", "00100", "00100", "00100", "00100", "00100"),
    "U": ("10001", "10001", "10001", "10001", "10001", "10001", "01110"),
    "V": ("10001", "10001", "10001", "10001", "10001", "01010", "00100"),
    "W": ("10001", "10001", "10001", "10101", "10101", "11011", "10001"),
    "X": ("10001", "10001", "01010", "00100", "01010", "10001", "10001"),
    "Y": ("10001", "10001", "01010", "00100", "00100", "00100", "00100"),
    "Z": ("11111", "00001", "00010", "00100", "01000", "10000", "11111"),
    "a": ("00000", "00000", "01110", "00001", "01111", "10001", "01111"),
    "b": ("10000", "10000", "11110", "10001", "10001", "10001", "11110"),
    "c": ("00000", "00000", "01110", "10000", "10000", "10001", "01110"),
    "d": ("00001", "00001", "01111", "10001", "10001", "10001", "01111"),
    "e": ("00000", "00000", "01110", "10001", "11111", "10000", "01110"),
    "f": ("00110", "01001", "01000", "11100", "01000", "01000", "01000"),
    "g": ("00000", "01111", "10001", "10001", "01111", "00001", "01110"),
    "h": ("10000", "10000", "11110", "10001", "10001", "10001", "10001"),
    "i": ("00100", "00000", "01100", "00100", "00100", "00100", "01110"),
    "j": ("00010", "00000", "00110", "00010", "00010", "10010", "01100"),
    "k": ("10000", "10000", "10010", "10100", "11000", "10100", "10010"),
    "l": ("01100", "00100", "00100", "00100", "00100", "00100", "01110"),
    "m": ("00000", "00000", "11010", "10101", "10101", "10001", "10001"),
    "n": ("00000", "00000", "11110", "10001", "10001", "10001", "10001"),
    "o": ("00000", "00000", "01110", "10001", "10001", "10001", "01110"),
    "p": ("00000", "00000", "11110", "10001", "11110", "10000", "10000"),
    "q": ("00000", "00000", "01111", "10001", "01111", "00001", "00001"),
    "r": ("00000", "00000", "10110", "11001", "10000", "10000", "10000"),
    "s": ("00000", "00000", "01111", "10000", "01110", "00001", "11110"),
    "t": ("01000", "01000", "11100", "01000", "01000", "01001", "00110"),
    "u": ("00000", "00000", "10001", "10001", "10001", "10011", "01101"),
    "v": ("00000", "00000", "10001", "10001", "10001", "01010", "00100"),
    "w": ("00000", "00000", "10001", "10001", "10101", "10101", "01010"),
    "x": ("00000", "00000", "10001", "01010", "00100", "01010", "10001"),
    "y": ("00000", "00000", "10001", "10001", "01111", "00001", "01110"),
    "z": ("00000", "00000", "11111", "00010", "00100", "01000", "11111"),
}


class PurePngChart:
    """Zero-dependency RGB PNG chart renderer using stdlib ``zlib`` + ``struct``."""

    def __init__(self, width: int = 900, height: int = 560, title: str = "") -> None:
        self.width = width
        self.height = height
        self.title = _ascii_safe(title)
        self.buf = bytearray([255] * (width * height * 3))
        self.ml, self.mr, self.mt, self.mb = 100, 40, 68, 76
        self.plot_w = width - self.ml - self.mr
        self.plot_h = height - self.mt - self.mb

        if self.title:
            self._draw_text_centered(self.width // 2, 24, self.title, (25, 25, 25), scale=2)

    def _set_px(self, x: int, y: int, rgb: Tuple[int, int, int]) -> None:
        if 0 <= x < self.width and 0 <= y < self.height:
            idx = (y * self.width + x) * 3
            self.buf[idx] = rgb[0]
            self.buf[idx + 1] = rgb[1]
            self.buf[idx + 2] = rgb[2]

    def _fill_rect(self, x0: int, y0: int, w: int, h: int, rgb: Tuple[int, int, int]) -> None:
        x1 = max(0, min(self.width, x0 + w))
        y1 = max(0, min(self.height, y0 + h))
        x0c = max(0, x0)
        y0c = max(0, y0)
        row_bytes = bytes(rgb) * (x1 - x0c)
        for y in range(y0c, y1):
            start = (y * self.width + x0c) * 3
            self.buf[start:start + len(row_bytes)] = row_bytes

    def _stroke_rect(self, x0: int, y0: int, w: int, h: int, rgb: Tuple[int, int, int]) -> None:
        self._draw_line(x0, y0, x0 + w, y0, rgb, 1)
        self._draw_line(x0 + w, y0, x0 + w, y0 + h, rgb, 1)
        self._draw_line(x0 + w, y0 + h, x0, y0 + h, rgb, 1)
        self._draw_line(x0, y0 + h, x0, y0, rgb, 1)

    def _draw_line(
        self, x0: float, y0: float, x1: float, y1: float, rgb: Tuple[int, int, int], thickness: int = 2
    ) -> None:
        ix0, iy0 = int(round(x0)), int(round(y0))
        ix1, iy1 = int(round(x1)), int(round(y1))
        dx = abs(ix1 - ix0)
        dy = abs(iy1 - iy0)
        sx = 1 if ix0 < ix1 else -1
        sy = 1 if iy0 < iy1 else -1
        err = dx - dy
        r = max(0, thickness - 1)
        while True:
            for ox in range(-r, r + 1):
                for oy in range(-r, r + 1):
                    if ox * ox + oy * oy <= r * r + 1:
                        self._set_px(ix0 + ox, iy0 + oy, rgb)
            if ix0 == ix1 and iy0 == iy1:
                break
            e2 = 2 * err
            if e2 > -dy:
                err -= dy
                ix0 += sx
            if e2 < dx:
                err += dx
                iy0 += sy

    def _draw_circle(
        self, cx: float, cy: float, radius: int, fill_rgb: Tuple[int, int, int], edge_rgb: Tuple[int, int, int]
    ) -> None:
        icx, icy = int(round(cx)), int(round(cy))
        r2 = radius * radius
        inner2 = max(0, (radius - 2) * (radius - 2))
        for dy in range(-radius, radius + 1):
            for dx in range(-radius, radius + 1):
                d2 = dx * dx + dy * dy
                if d2 <= r2:
                    self._set_px(icx + dx, icy + dy, fill_rgb if d2 <= inner2 else edge_rgb)

    def _draw_text(
        self, x: int, y: int, text: str, rgb: Tuple[int, int, int], scale: int = 1, vertical: bool = False
    ) -> None:
        text = _ascii_safe(text)
        adv = 6 * scale
        for idx, ch in enumerate(text):
            glyph = _FONT_5X7.get(ch, _FONT_5X7[" "])
            for row_idx, row_str in enumerate(glyph):
                for col_idx, bit in enumerate(row_str):
                    if bit == "1":
                        for sy in range(scale):
                            for sx in range(scale):
                                if not vertical:
                                    px = x + idx * adv + col_idx * scale + sx
                                    py = y + row_idx * scale + sy
                                else:
                                    px = x + row_idx * scale + sy
                                    py = y - idx * adv - col_idx * scale - sx
                                self._set_px(px, py, rgb)

    def _text_width(self, text: str, scale: int = 1) -> int:
        return max(0, len(_ascii_safe(text)) * 6 * scale - scale)

    def _draw_text_centered(self, cx: int, y: int, text: str, rgb: Tuple[int, int, int], scale: int = 1) -> None:
        w = self._text_width(text, scale)
        self._draw_text(cx - w // 2, y, text, rgb, scale=scale)

    def draw_line_series(
        self,
        series_list: List[Dict[str, Any]],
        xlabel: str,
        ylabel: str,
        ymin_zero: bool = True,
        x_tick_labels: Optional[Sequence[str]] = None,
    ) -> None:
        all_x = [float(pt) for s in series_list for pt in s["x"]]
        all_y = [float(pt) for s in series_list for pt in s["y"]]
        if not all_x or not all_y:
            return

        min_x, max_x = min(all_x), max(all_x)
        if min_x == max_x:
            min_x -= 1.0
            max_x += 1.0

        min_y = 0.0 if ymin_zero else min(all_y)
        max_y = max(all_y)
        for s in series_list:
            cis = s.get("ci") or []
            for y, ci in zip(s["y"], cis):
                max_y = max(max_y, y + ci)
                if not ymin_zero:
                    min_y = min(min_y, y - ci)
        if max_y <= min_y:
            max_y = min_y + 1.0
        max_y *= 1.10

        def to_screen(xv: float, yv: float) -> Tuple[float, float]:
            sx = self.ml + ((xv - min_x) / (max_x - min_x)) * self.plot_w
            sy = self.height - self.mb - ((yv - min_y) / (max_y - min_y)) * self.plot_h
            return sx, sy

        # Horizontal grid & Y tick labels
        for i in range(6):
            yv = min_y + (max_y - min_y) * (i / 5.0)
            _, sy = to_screen(min_x, yv)
            self._draw_line(self.ml, sy, self.width - self.mr, sy, (225, 225, 225), 1)
            y_str = f"{yv:.2f}" if max_y < 5 else (f"{yv:.1f}" if max_y < 100 else f"{yv:.0f}")
            tw = self._text_width(y_str, scale=2)
            self._draw_text(self.ml - tw - 10, int(sy) - 7, y_str, (60, 60, 60), scale=2)

        # Axes box
        self._stroke_rect(self.ml, self.mt, self.plot_w, self.plot_h, (40, 40, 40))

        # X ticks
        unique_x = sorted(set(all_x))
        for idx, xv in enumerate(unique_x):
            sx, _ = to_screen(xv, min_y)
            self._draw_line(sx, self.height - self.mb, sx, self.height - self.mb + 6, (40, 40, 40), 1)
            if x_tick_labels is not None and idx < len(x_tick_labels):
                lbl = x_tick_labels[idx]
            else:
                lbl = f"{xv:.1f}" if xv % 1 != 0 else f"{int(xv)}"
            self._draw_text_centered(int(sx), self.height - self.mb + 14, lbl, (60, 60, 60), scale=2)

        # Axis titles
        self._draw_text_centered(self.ml + self.plot_w // 2, self.height - 26, xlabel, (25, 25, 25), scale=2)
        yt_len = self._text_width(ylabel, scale=2)
        self._draw_text(18, self.mt + self.plot_h // 2 + yt_len // 2, ylabel, (25, 25, 25), scale=2, vertical=True)

        # Series
        legend_items: List[Tuple[str, Tuple[int, int, int]]] = []
        sampled_screen_pts: List[Tuple[float, float]] = []
        for idx, s in enumerate(series_list):
            color = PALETTE_RGB[idx % len(PALETTE_RGB)]
            legend_items.append((_ascii_safe(s["label"]), color))
            cis = s.get("ci") or [0.0] * len(s["x"])
            pts = sorted(zip(s["x"], s["y"], cis), key=lambda p: p[0])

            for j in range(len(pts) - 1):
                x0, y0, _ = pts[j]
                x1, y1, _ = pts[j + 1]
                sx0, sy0 = to_screen(x0, y0)
                sx1, sy1 = to_screen(x1, y1)
                self._draw_line(sx0, sy0, sx1, sy1, color, 2)
                for k in range(11):
                    t = k / 10.0
                    sampled_screen_pts.append((sx0 + t * (sx1 - sx0), sy0 + t * (sy1 - sy0)))

            for xv, yv, ci in pts:
                sx, sy = to_screen(xv, yv)
                sampled_screen_pts.append((sx, sy))
                if ci > 0:
                    _, sy_top = to_screen(xv, yv + ci)
                    _, sy_bot = to_screen(xv, max(min_y, yv - ci))
                    self._draw_line(sx, sy_top, sx, sy_bot, color, 1)
                    self._draw_line(sx - 4, sy_top, sx + 4, sy_top, color, 1)
                    self._draw_line(sx - 4, sy_bot, sx + 4, sy_bot, color, 1)
                    sampled_screen_pts.append((sx, sy_top))
                    sampled_screen_pts.append((sx, sy_bot))
                self._draw_circle(sx, sy, 5, (255, 255, 255), color)

        # Legend box placed in the corner with fewest overlapping curve samples
        if legend_items:
            max_lbl_w = max(self._text_width(lbl, scale=2) for lbl, _ in legend_items)
            box_w = 50 + max_lbl_w
            box_h = 16 + len(legend_items) * 24
            candidates = [
                (self.ml + 14, self.mt + 12),
                (self.width - self.mr - box_w - 14, self.mt + 12),
                (self.width - self.mr - box_w - 14, self.height - self.mb - box_h - 12),
                (self.ml + 14, self.height - self.mb - box_h - 12),
            ]

            def _hits(bx0: int, by0: int) -> Tuple[int, float]:
                pad = 8
                count = 0
                min_dist = 1e9
                cx, cy = bx0 + box_w / 2.0, by0 + box_h / 2.0
                for px, py in sampled_screen_pts:
                    if bx0 - pad <= px <= bx0 + box_w + pad and by0 - pad <= py <= by0 + box_h + pad:
                        count += 1
                    d = math.hypot(px - cx, py - cy)
                    if d < min_dist:
                        min_dist = d
                return count, -min_dist

            bx, by = min(candidates, key=lambda c: _hits(c[0], c[1]))
            self._fill_rect(bx, by, box_w, box_h, (250, 250, 250))
            self._stroke_rect(bx, by, box_w, box_h, (170, 170, 170))
            for i, (lbl, color) in enumerate(legend_items):
                iy = by + 16 + i * 24
                self._draw_line(bx + 10, iy, bx + 32, iy, color, 2)
                self._draw_circle(bx + 21, iy, 4, (255, 255, 255), color)
                self._draw_text(bx + 40, iy - 7, lbl, (35, 35, 35), scale=2)

    def save(self, file_path: Path) -> None:
        file_path.parent.mkdir(parents=True, exist_ok=True)
        stride = self.width * 3
        raw = bytearray()
        for y in range(self.height):
            raw.append(0)
            start = y * stride
            raw.extend(self.buf[start:start + stride])

        def chunk(tag: bytes, data: bytes) -> bytes:
            return struct.pack("!I", len(data)) + tag + data + struct.pack("!I", zlib.crc32(tag + data) & 0xFFFFFFFF)

        ihdr = struct.pack("!IIBBBBB", self.width, self.height, 8, 2, 0, 0, 0)
        png_bytes = (
            b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(bytes(raw), level=6))
            + chunk(b"IEND", b"")
        )
        file_path.write_bytes(png_bytes)
        logger.info("Saved figure (PurePNG): %s", file_path)


if HAVE_CAIRO:
    class CairoChart:  # pragma: no cover - optional when pycairo is installed
        """High-quality 2D scientific chart renderer powered by PyCairo."""

        def __init__(self, width: int = 800, height: int = 500, title: str = "") -> None:
            self.width = width
            self.height = height
            self.title = title
            self.surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, width, height)
            self.ctx = cairo.Context(self.surface)
            self.ml, self.mr, self.mt, self.mb = 90, 40, 60, 70
            self.plot_w = self.width - self.ml - self.mr
            self.plot_h = self.height - self.mt - self.mb
            self.colors = [(r / 255.0, g / 255.0, b / 255.0) for r, g, b in PALETTE_RGB]
            self.ctx.set_source_rgb(1.0, 1.0, 1.0)
            self.ctx.paint()
            if self.title:
                self.ctx.set_source_rgb(0.1, 0.1, 0.1)
                self.ctx.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
                self.ctx.set_font_size(16)
                extents = self.ctx.text_extents(self.title)
                self.ctx.move_to((self.width - extents.width) / 2.0, 35)
                self.ctx.show_text(self.title)

        def draw_line_series(
            self,
            series_list: List[Dict[str, Any]],
            xlabel: str,
            ylabel: str,
            ymin_zero: bool = True,
            x_tick_labels: Optional[Sequence[str]] = None,
        ) -> None:
            all_x = [pt for s in series_list for pt in s["x"]]
            all_y = [pt for s in series_list for pt in s["y"]]
            if not all_x or not all_y:
                return
            min_x, max_x = min(all_x), max(all_x)
            if min_x == max_x:
                min_x -= 1.0
                max_x += 1.0
            min_y = 0.0 if ymin_zero else min(all_y)
            max_y = max(all_y)
            for s in series_list:
                for y, ci in zip(s["y"], s.get("ci") or []):
                    max_y = max(max_y, y + ci)
            if max_y <= min_y:
                max_y = min_y + 1.0
            max_y *= 1.08

            def to_screen(xv: float, yv: float) -> Tuple[float, float]:
                sx = self.ml + ((xv - min_x) / (max_x - min_x)) * self.plot_w
                sy = self.height - self.mb - ((yv - min_y) / (max_y - min_y)) * self.plot_h
                return sx, sy

            self.ctx.set_line_width(0.7)
            for i in range(6):
                yv = min_y + (max_y - min_y) * (i / 5.0)
                _, sy = to_screen(min_x, yv)
                self.ctx.set_source_rgb(0.9, 0.9, 0.9)
                self.ctx.move_to(self.ml, sy)
                self.ctx.line_to(self.width - self.mr, sy)
                self.ctx.stroke()
                self.ctx.set_source_rgb(0.3, 0.3, 0.3)
                self.ctx.set_font_size(11)
                y_str = f"{yv:.2f}" if max_y < 5 else (f"{yv:.1f}" if max_y < 100 else f"{yv:.0f}")
                extents = self.ctx.text_extents(y_str)
                self.ctx.move_to(self.ml - extents.width - 10, sy + 4)
                self.ctx.show_text(y_str)

            self.ctx.set_source_rgb(0.2, 0.2, 0.2)
            self.ctx.set_line_width(1.2)
            self.ctx.rectangle(self.ml, self.mt, self.plot_w, self.plot_h)
            self.ctx.stroke()

            for idx, xv in enumerate(sorted(set(all_x))):
                sx, _ = to_screen(xv, min_y)
                self.ctx.move_to(sx, self.height - self.mb)
                self.ctx.line_to(sx, self.height - self.mb + 5)
                self.ctx.stroke()
                lbl = x_tick_labels[idx] if x_tick_labels and idx < len(x_tick_labels) else (
                    f"{xv:.1f}" if isinstance(xv, float) and xv % 1 != 0 else f"{int(xv)}"
                )
                extents = self.ctx.text_extents(lbl)
                self.ctx.move_to(sx - extents.width / 2.0, self.height - self.mb + 20)
                self.ctx.show_text(lbl)

            self.ctx.set_source_rgb(0.1, 0.1, 0.1)
            self.ctx.set_font_size(12)
            x_ext = self.ctx.text_extents(xlabel)
            self.ctx.move_to(self.ml + (self.plot_w - x_ext.width) / 2.0, self.height - 18)
            self.ctx.show_text(xlabel)
            self.ctx.save()
            self.ctx.translate(25, self.mt + self.plot_h / 2.0)
            self.ctx.rotate(-math.pi / 2.0)
            y_ext = self.ctx.text_extents(ylabel)
            self.ctx.move_to(-y_ext.width / 2.0, 0)
            self.ctx.show_text(ylabel)
            self.ctx.restore()

            for idx, s in enumerate(series_list):
                color = self.colors[idx % len(self.colors)]
                cis = s.get("ci") or [0.0] * len(s["x"])
                pts = sorted(zip(s["x"], s["y"], cis), key=lambda p: p[0])
                self.ctx.set_source_rgb(*color)
                self.ctx.set_line_width(2.2)
                for j, (xv, yv, _) in enumerate(pts):
                    sx, sy = to_screen(xv, yv)
                    self.ctx.move_to(sx, sy) if j == 0 else self.ctx.line_to(sx, sy)
                self.ctx.stroke()
                for xv, yv, ci in pts:
                    sx, sy = to_screen(xv, yv)
                    if ci > 0:
                        _, sy_top = to_screen(xv, yv + ci)
                        _, sy_bot = to_screen(xv, max(min_y, yv - ci))
                        self.ctx.set_line_width(1.2)
                        self.ctx.move_to(sx, sy_top)
                        self.ctx.line_to(sx, sy_bot)
                        self.ctx.stroke()
                    self.ctx.set_source_rgb(1.0, 1.0, 1.0)
                    self.ctx.arc(sx, sy, 4.0, 0, 2 * math.pi)
                    self.ctx.fill()
                    self.ctx.set_source_rgb(*color)
                    self.ctx.arc(sx, sy, 4.0, 0, 2 * math.pi)
                    self.ctx.stroke()

        def save(self, file_path: Path) -> None:
            file_path.parent.mkdir(parents=True, exist_ok=True)
            self.surface.write_to_png(str(file_path))
            logger.info("Saved figure (Cairo): %s", file_path)


def _render_chart(
    file_path: Path,
    title: str,
    series_list: List[Dict[str, Any]],
    xlabel: str,
    ylabel: str,
    x_tick_labels: Optional[Sequence[str]] = None,
) -> None:
    """Render using Matplotlib if available, else PyCairo, else PurePngChart."""
    if HAVE_MATPLOTLIB and plt is not None:
        file_path.parent.mkdir(parents=True, exist_ok=True)
        fig, ax = plt.subplots(figsize=(8.5, 5.2), dpi=150)
        for idx, s in enumerate(series_list):
            color = tuple(c / 255.0 for c in PALETTE_RGB[idx % len(PALETTE_RGB)])
            cis = s.get("ci")
            if cis and any(c > 0 for c in cis):
                ax.errorbar(
                    s["x"], s["y"], yerr=cis, marker="o", linewidth=2, capsize=4,
                    label=s["label"], color=color,
                )
            else:
                ax.plot(s["x"], s["y"], marker="o", linewidth=2, label=s["label"], color=color)
        if x_tick_labels is not None and series_list:
            ax.set_xticks(series_list[0]["x"])
            ax.set_xticklabels(x_tick_labels)
        ax.set_title(title, fontweight="bold")
        ax.set_xlabel(xlabel)
        ax.set_ylabel(ylabel)
        ax.set_ylim(bottom=0.0)
        ax.grid(True, linestyle="--", alpha=0.4)
        ax.legend()
        fig.tight_layout()
        fig.savefig(file_path)
        plt.close(fig)
        logger.info("Saved figure (Matplotlib): %s", file_path)
        return

    chart_cls = CairoChart if HAVE_CAIRO else PurePngChart
    chart = chart_cls(title=title)
    chart.draw_line_series(
        series_list=series_list,
        xlabel=xlabel,
        ylabel=ylabel,
        x_tick_labels=x_tick_labels,
    )
    chart.save(file_path)


# ============================================================================
# High-Level Plot Generation Functions
# ============================================================================

def plot_ofat_arrival_rates(results_dir: Path, output_dir: Path) -> None:
    """Plot Response Time W, R95, and Throughput X vs Arrival Rate lambda."""
    lambdas = [30, 60, 90, 105, 115]
    xs, w_vals, w_ci, r95_vals, r95_ci, x_vals, x_ci = [], [], [], [], [], [], []

    for lam in lambdas:
        sum_file = results_dir / "param_sweeps" / f"sweep_lambda_{lam}" / "summary.json"
        if sum_file.exists():
            with open(sum_file, "r", encoding="utf-8") as f:
                d = json.load(f)["metrics"]
            xs.append(lam)
            w_vals.append(d["response_time_ms"]["mean"])
            w_ci.append(d["response_time_ms"]["ci95_half_width"])
            r95_vals.append(d["response_time_p95_ms"]["mean"])
            r95_ci.append(d["response_time_p95_ms"]["ci95_half_width"])
            x_vals.append(d["throughput_req_s"]["mean"])
            x_ci.append(d["throughput_req_s"]["ci95_half_width"])

    if not xs:
        return

    _render_chart(
        output_dir / "fig_ofat_arrival_rates.png",
        "Response Time vs. Arrival Rate (OFAT Sweep)",
        [
            {"label": "Mean Response Time W (ms)", "x": xs, "y": w_vals, "ci": w_ci},
            {"label": "95th Percentile R95 (ms)", "x": xs, "y": r95_vals, "ci": r95_ci},
        ],
        xlabel="Arrival Rate lambda (req/s)",
        ylabel="Response Time (ms)",
    )
    _render_chart(
        output_dir / "fig_throughput_vs_lambda.png",
        "System Throughput vs. Arrival Rate",
        [{"label": "Throughput X (req/s)", "x": xs, "y": x_vals, "ci": x_ci}],
        xlabel="Arrival Rate lambda (req/s)",
        ylabel="Throughput X (req/s)",
    )


def plot_ofat_workers_and_buffer(results_dir: Path, output_dir: Path) -> None:
    """Plot Response Time and Blocking vs Worker Count c2 and Buffer K."""
    c2_list = [3, 4, 5, 6]
    xs_c, w_c2, w_c2_ci = [], [], []
    for c in c2_list:
        sum_file = results_dir / "param_sweeps" / f"sweep_c2_{c}" / "summary.json"
        if sum_file.exists():
            with open(sum_file, "r", encoding="utf-8") as f:
                d = json.load(f)["metrics"]
            xs_c.append(c)
            w_c2.append(d["response_time_ms"]["mean"])
            w_c2_ci.append(d["response_time_ms"]["ci95_half_width"])

    if xs_c:
        _render_chart(
            output_dir / "fig_ofat_worker_capacity.png",
            "Response Time vs. Worker Pool Threads (c2)",
            [{"label": "Mean Response Time W (ms)", "x": xs_c, "y": w_c2, "ci": w_c2_ci}],
            xlabel="Worker Count (c2)",
            ylabel="Response Time W (ms)",
        )

    k_items = [("10", "sweep_K_10"), ("20", "sweep_K_20"), ("50", "sweep_K_50"), ("inf", "sweep_K_inf")]
    kx, k_labels, w_k, w_k_ci, pb_k, pb_k_ci = [], [], [], [], [], []
    for idx, (lbl, sid) in enumerate(k_items):
        sum_file = results_dir / "param_sweeps" / sid / "summary.json"
        if sum_file.exists():
            with open(sum_file, "r", encoding="utf-8") as f:
                d = json.load(f)["metrics"]
            kx.append(idx)
            k_labels.append(lbl)
            w_k.append(d["response_time_ms"]["mean"])
            w_k_ci.append(d["response_time_ms"]["ci95_half_width"])
            pb_k.append(d["blocking_probability"]["mean"] * 100.0)
            pb_k_ci.append(d["blocking_probability"]["ci95_half_width"] * 100.0)

    if kx:
        _render_chart(
            output_dir / "fig_ofat_buffer_capacity.png",
            "Response Time vs. Buffer Capacity (K)",
            [{"label": "Mean Response Time W (ms)", "x": kx, "y": w_k, "ci": w_k_ci}],
            xlabel="Buffer Capacity K (requests)",
            ylabel="Response Time W (ms)",
            x_tick_labels=k_labels,
        )
        _render_chart(
            output_dir / "fig_ofat_buffer_blocking.png",
            "Blocking Probability vs. Buffer Capacity (K)",
            [{"label": "P_block (%)", "x": kx, "y": pb_k, "ci": pb_k_ci}],
            xlabel="Buffer Capacity K (requests)",
            ylabel="Blocking Probability (%)",
            x_tick_labels=k_labels,
        )


def plot_g3_mode_comparison(results_dir: Path, output_dir: Path) -> None:
    """Plot Non-blocking vs Blocking across arrival rates."""
    lambdas = [30, 60, 90, 105]
    xs, w_nb, w_nb_ci, w_bl, w_bl_ci = [], [], [], [], []
    pb_nb, pb_nb_ci, pb_bl, pb_bl_ci = [], [], [], []

    for lam in lambdas:
        f_nb = results_dir / "g3_modes" / f"g3_non-blocking_lambda_{lam}" / "summary.json"
        f_bl = results_dir / "g3_modes" / f"g3_blocking_lambda_{lam}" / "summary.json"
        if f_nb.exists() and f_bl.exists():
            with open(f_nb, "r", encoding="utf-8") as f:
                d_nb = json.load(f)["metrics"]
            with open(f_bl, "r", encoding="utf-8") as f:
                d_bl = json.load(f)["metrics"]
            xs.append(lam)
            w_nb.append(d_nb["response_time_ms"]["mean"])
            w_nb_ci.append(d_nb["response_time_ms"]["ci95_half_width"])
            w_bl.append(d_bl["response_time_ms"]["mean"])
            w_bl_ci.append(d_bl["response_time_ms"]["ci95_half_width"])
            pb_nb.append(d_nb["blocking_probability"]["mean"] * 100.0)
            pb_nb_ci.append(d_nb["blocking_probability"]["ci95_half_width"] * 100.0)
            pb_bl.append(d_bl["blocking_probability"]["mean"] * 100.0)
            pb_bl_ci.append(d_bl["blocking_probability"]["ci95_half_width"] * 100.0)

    if xs:
        _render_chart(
            output_dir / "fig_g3_mode_comparison_time.png",
            "G3 Comparison: Response Time (Non-blocking vs. Blocking)",
            [
                {"label": "Non-blocking Mode (ms)", "x": xs, "y": w_nb, "ci": w_nb_ci},
                {"label": "Blocking Mode (ms)", "x": xs, "y": w_bl, "ci": w_bl_ci},
            ],
            xlabel="Arrival Rate lambda (req/s)",
            ylabel="Mean Response Time W (ms)",
        )
        _render_chart(
            output_dir / "fig_g3_mode_comparison_blocking.png",
            "G3 Comparison: Blocking Probability (%)",
            [
                {"label": "Non-blocking P_block (%)", "x": xs, "y": pb_nb, "ci": pb_nb_ci},
                {"label": "Blocking P_block (%)", "x": xs, "y": pb_bl, "ci": pb_bl_ci},
            ],
            xlabel="Arrival Rate lambda (req/s)",
            ylabel="Blocking Probability (%)",
        )


def plot_g4_sensitivity(results_dir: Path, output_dir: Path) -> None:
    """Plot G4 Variance Sensitivity (CV_A in {1, 2}, CV_S in {0, 0.5, 1, 2})."""
    cv_s_vals = [0.0, 0.5, 1.0, 2.0]
    xs, w_cva1, w_cva1_ci, w_cva2, w_cva2_ci = [], [], [], [], []

    for cv_s in cv_s_vals:
        label = str(cv_s).replace(".", "_")
        f1 = results_dir / "g4_sensitivity" / f"g4_cva_1_cvs_{label}" / "summary.json"
        f2 = results_dir / "g4_sensitivity" / f"g4_cva_2_cvs_{label}" / "summary.json"
        if f1.exists() and f2.exists():
            with open(f1, "r", encoding="utf-8") as f:
                d1 = json.load(f)["metrics"]
            with open(f2, "r", encoding="utf-8") as f:
                d2 = json.load(f)["metrics"]
            xs.append(cv_s)
            w_cva1.append(d1["response_time_ms"]["mean"])
            w_cva1_ci.append(d1["response_time_ms"]["ci95_half_width"])
            w_cva2.append(d2["response_time_ms"]["mean"])
            w_cva2_ci.append(d2["response_time_ms"]["ci95_half_width"])

    if xs:
        _render_chart(
            output_dir / "fig_g4_variance_sensitivity.png",
            "G4 Sensitivity: Response Time vs. Service & Arrival Variance",
            [
                {"label": "Poisson Arrivals (CV_A = 1.0)", "x": xs, "y": w_cva1, "ci": w_cva1_ci},
                {"label": "Bursty Arrivals (CV_A = 2.0)", "x": xs, "y": w_cva2, "ci": w_cva2_ci},
            ],
            xlabel="Service Time CV_S",
            ylabel="Mean Response Time W (ms)",
        )


def main() -> None:
    results_dir = Path("results")
    output_dir = Path("results/figures")
    output_dir.mkdir(parents=True, exist_ok=True)

    logger.info("Generating automated figures from results in '%s'...", results_dir)
    plot_ofat_arrival_rates(results_dir, output_dir)
    plot_ofat_workers_and_buffer(results_dir, output_dir)
    plot_g3_mode_comparison(results_dir, output_dir)
    plot_g4_sensitivity(results_dir, output_dir)
    logger.info("All figures generated successfully under '%s'.", output_dir)


if __name__ == "__main__":
    main()
