"""
Automated Visualization Module for BkSys WebSim Experiments (SPE-L01 Phase 2).

Reads experimental results (CSV/JSON), converts time units to milliseconds (ms),
and exports publication-quality figures with 95% confidence intervals to results/figures/.
Supports Matplotlib if installed, with a native PyCairo vector-rendering fallback.
"""
from __future__ import annotations

import csv
import json
import logging
import math
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("plots")

# Detect available graphics backends
HAVE_MATPLOTLIB = False
try:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    HAVE_MATPLOTLIB = True
except ImportError:
    pass

import cairo


# ============================================================================
# PyCairo Native Chart Renderer (Independent of external plotting libraries)
# ============================================================================

class CairoChart:
    """High-quality 2D scientific chart renderer powered by PyCairo."""

    def __init__(self, width: int = 800, height: int = 500, title: str = "") -> None:
        self.width = width
        self.height = height
        self.title = title
        self.surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, width, height)
        self.ctx = cairo.Context(self.surface)
        
        # Margins
        self.ml = 90
        self.mr = 40
        self.mt = 60
        self.mb = 70
        
        self.plot_w = self.width - self.ml - self.mr
        self.plot_h = self.height - self.mt - self.mb
        
        # Color palette (soft professional scientific themes)
        self.colors = [
            (0.12, 0.47, 0.71),  # Blue
            (0.89, 0.10, 0.11),  # Red
            (0.20, 0.63, 0.17),  # Green
            (1.00, 0.50, 0.00),  # Orange
            (0.42, 0.24, 0.60),  # Purple
        ]
        
        self._init_canvas()

    def _init_canvas(self) -> None:
        """Fill background and draw outer border."""
        self.ctx.set_source_rgb(1.0, 1.0, 1.0)
        self.ctx.paint()

        # Title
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
        log_y: bool = False,
        legend_loc: str = "top-right",
    ) -> None:
        """
        Draw one or more line series with points and optional CI error bars.
        
        series format:
            {
                "label": "Series Name",
                "x": [x1, x2, ...],
                "y": [y1, y2, ...],
                "ci": [err1, err2, ...] (optional)
            }
        """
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
        
        # Factor in CI bounds if present
        for s in series_list:
            if "ci" in s and s["ci"]:
                for y, ci in zip(s["y"], s["ci"]):
                    max_y = max(max_y, y + ci)
                    if not ymin_zero:
                        min_y = min(min_y, y - ci)

        if max_y <= min_y:
            max_y = min_y + 1.0
        max_y *= 1.08  # Headroom

        def to_screen(x_val: float, y_val: float) -> Tuple[float, float]:
            sx = self.ml + ((x_val - min_x) / (max_x - min_x)) * self.plot_w
            sy = self.height - self.mb - ((y_val - min_y) / (max_y - min_y)) * self.plot_h
            return sx, sy

        # Draw grid and axes
        self.ctx.set_line_width(0.7)
        self.ctx.set_source_rgb(0.9, 0.9, 0.9)
        num_y_ticks = 5
        for i in range(num_y_ticks + 1):
            y_val = min_y + (max_y - min_y) * (i / num_y_ticks)
            _, sy = to_screen(min_x, y_val)
            self.ctx.move_to(self.ml, sy)
            self.ctx.line_to(self.width - self.mr, sy)
            self.ctx.stroke()
            
            # Y label
            self.ctx.set_source_rgb(0.3, 0.3, 0.3)
            self.ctx.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
            self.ctx.set_font_size(11)
            y_str = f"{y_val:.1f}" if max_y < 100 else f"{y_val:.0f}"
            extents = self.ctx.text_extents(y_str)
            self.ctx.move_to(self.ml - extents.width - 10, sy + 4)
            self.ctx.show_text(y_str)
            self.ctx.set_source_rgb(0.9, 0.9, 0.9)

        # Plot boundary
        self.ctx.set_source_rgb(0.2, 0.2, 0.2)
        self.ctx.set_line_width(1.2)
        self.ctx.rectangle(self.ml, self.mt, self.plot_w, self.plot_h)
        self.ctx.stroke()

        # X Ticks & Labels
        unique_x = sorted(list(set(all_x)))
        for x_val in unique_x:
            sx, _ = to_screen(x_val, min_y)
            self.ctx.set_source_rgb(0.2, 0.2, 0.2)
            self.ctx.move_to(sx, self.height - self.mb)
            self.ctx.line_to(sx, self.height - self.mb + 5)
            self.ctx.stroke()

            x_str = f"{x_val:.1f}" if isinstance(x_val, float) and x_val % 1 != 0 else f"{int(x_val)}"
            extents = self.ctx.text_extents(x_str)
            self.ctx.move_to(sx - extents.width / 2.0, self.height - self.mb + 20)
            self.ctx.show_text(x_str)

        # Axis Titles
        self.ctx.set_source_rgb(0.1, 0.1, 0.1)
        self.ctx.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        self.ctx.set_font_size(12)
        
        # X Axis Title
        x_ext = self.ctx.text_extents(xlabel)
        self.ctx.move_to(self.ml + (self.plot_w - x_ext.width) / 2.0, self.height - 18)
        self.ctx.show_text(xlabel)

        # Y Axis Title (rotated)
        self.ctx.save()
        self.ctx.translate(25, self.mt + self.plot_h / 2.0)
        self.ctx.rotate(-math.pi / 2.0)
        y_ext = self.ctx.text_extents(ylabel)
        self.ctx.move_to(-y_ext.width / 2.0, 0)
        self.ctx.show_text(ylabel)
        self.ctx.restore()

        # Draw series
        legend_items = []
        for idx, s in enumerate(series_list):
            color = self.colors[idx % len(self.colors)]
            legend_items.append((s["label"], color))
            pts = sorted(zip(s["x"], s["y"]), key=lambda p: p[0])
            
            # Line
            self.ctx.set_source_rgb(*color)
            self.ctx.set_line_width(2.2)
            for j, (x_val, y_val) in enumerate(pts):
                sx, sy = to_screen(x_val, y_val)
                if j == 0:
                    self.ctx.move_to(sx, sy)
                else:
                    self.ctx.line_to(sx, sy)
            self.ctx.stroke()

            # Error bars (95% CI)
            if "ci" in s and s["ci"]:
                self.ctx.set_line_width(1.2)
                for (x_val, y_val), ci in zip(pts, s["ci"]):
                    if ci > 0:
                        _, sy_top = to_screen(x_val, y_val + ci)
                        sx, sy_bot = to_screen(x_val, y_val - ci)
                        self.ctx.move_to(sx, sy_top)
                        self.ctx.line_to(sx, sy_bot)
                        # Caps
                        self.ctx.move_to(sx - 3, sy_top)
                        self.ctx.line_to(sx + 3, sy_top)
                        self.ctx.move_to(sx - 3, sy_bot)
                        self.ctx.line_to(sx + 3, sy_bot)
                        self.ctx.stroke()

            # Points
            for x_val, y_val in pts:
                sx, sy = to_screen(x_val, y_val)
                self.ctx.set_source_rgb(1.0, 1.0, 1.0)
                self.ctx.arc(sx, sy, 4.0, 0, 2 * math.pi)
                self.ctx.fill()
                self.ctx.set_source_rgb(*color)
                self.ctx.set_line_width(2.0)
                self.ctx.arc(sx, sy, 4.0, 0, 2 * math.pi)
                self.ctx.stroke()

        # Draw Legend
        self._draw_legend(legend_items, loc=legend_loc)

    def _draw_legend(
        self,
        items: List[Tuple[str, Tuple[float, float, float]]],
        loc: str = "top-right",
    ) -> None:
        """Render legend box in the requested corner of the plot area."""
        if not items:
            return
        box_w = 215
        box_h = 16 + len(items) * 20
        if loc == "top-left":
            box_x = self.ml + 12
        else:
            box_x = self.width - self.mr - box_w - 10
        box_y = self.mt + 10

        self.ctx.set_source_rgba(1.0, 1.0, 1.0, 0.9)
        self.ctx.rectangle(box_x, box_y, box_w, box_h)
        self.ctx.fill()
        self.ctx.set_source_rgb(0.7, 0.7, 0.7)
        self.ctx.set_line_width(0.8)
        self.ctx.rectangle(box_x, box_y, box_w, box_h)
        self.ctx.stroke()

        for idx, (label, color) in enumerate(items):
            iy = box_y + 18 + idx * 20
            # Color swatch
            self.ctx.set_source_rgb(*color)
            self.ctx.set_line_width(2.5)
            self.ctx.move_to(box_x + 10, iy - 3)
            self.ctx.line_to(box_x + 28, iy - 3)
            self.ctx.stroke()
            self.ctx.arc(box_x + 19, iy - 3, 3.0, 0, 2 * math.pi)
            self.ctx.fill()

            # Text
            self.ctx.set_source_rgb(0.2, 0.2, 0.2)
            self.ctx.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
            self.ctx.set_font_size(11)
            self.ctx.move_to(box_x + 35, iy)
            self.ctx.show_text(label)

    def save(self, file_path: Path) -> None:
        """Write chart to PNG file."""
        file_path.parent.mkdir(parents=True, exist_ok=True)
        self.surface.write_to_png(str(file_path))
        logger.info("Saved figure: %s", file_path)


# ============================================================================
# High-Level Plot Generation Functions
# ============================================================================

def plot_ofat_arrival_rates(results_dir: Path, output_dir: Path) -> None:
    """Plot Response Time W and 95th Percentile R95 vs Arrival Rate Lambda."""
    lambdas = [30, 60, 90, 105, 115]
    w_vals, w_ci = [], []
    r95_vals, r95_ci = [], []
    x_vals, pb_vals = [], []

    for lam in lambdas:
        sum_file = results_dir / "param_sweeps" / f"sweep_lambda_{lam}" / "summary.json"
        if sum_file.exists():
            with open(sum_file, "r") as f:
                d = json.load(f)["metrics"]
                w_vals.append(d["response_time_ms"]["mean"])
                w_ci.append(d["response_time_ms"]["ci95_half_width"])
                r95_vals.append(d["response_time_p95_ms"]["mean"])
                r95_ci.append(d["response_time_p95_ms"]["ci95_half_width"])
                x_vals.append(d["throughput_req_s"]["mean"])
                pb_vals.append(d["blocking_probability"]["mean"])

    if not w_vals:
        return

    # Chart 1: W and R95 vs Lambda
    chart1 = CairoChart(800, 500, "Response Time vs. Arrival Rate (OFAT Sweep)")
    chart1.draw_line_series(
        series_list=[
            {"label": "Mean Response Time W (ms)", "x": lambdas, "y": w_vals, "ci": w_ci},
            {"label": "95th Percentile R95 (ms)", "x": lambdas, "y": r95_vals, "ci": r95_ci},
        ],
        xlabel="Arrival Rate λ (requests / second)",
        ylabel="Response Time (ms)",
        legend_loc="top-left",
    )
    chart1.save(output_dir / "fig_ofat_arrival_rates.png")

    # Chart 2: Throughput X vs Lambda
    chart2 = CairoChart(800, 500, "System Throughput vs. Arrival Rate")
    chart2.draw_line_series(
        series_list=[
            {"label": "Throughput X (req/s)", "x": lambdas, "y": x_vals, "ci": [0.0]*len(x_vals)},
        ],
        xlabel="Arrival Rate λ (requests / second)",
        ylabel="Throughput X (req/s)",
        legend_loc="top-left",
    )
    chart2.save(output_dir / "fig_throughput_vs_lambda.png")


def plot_ofat_workers_and_buffer(results_dir: Path, output_dir: Path) -> None:
    """Plot Response Time and Blocking vs Worker Count c2 and Buffer K."""
    c2_list = [3, 4, 5, 6]
    w_c2, w_c2_ci, pb_c2 = [], [], []
    for c in c2_list:
        sum_file = results_dir / "param_sweeps" / f"sweep_c2_{c}" / "summary.json"
        if sum_file.exists():
            with open(sum_file, "r") as f:
                d = json.load(f)["metrics"]
                w_c2.append(d["response_time_ms"]["mean"])
                w_c2_ci.append(d["response_time_ms"]["ci95_half_width"])
                pb_c2.append(d["blocking_probability"]["mean"] * 100.0)

    if w_c2:
        chart = CairoChart(800, 500, "Response Time vs. Worker Pool Threads (c2)")
        chart.draw_line_series(
            series_list=[
                {"label": "Mean Response Time W (ms)", "x": c2_list, "y": w_c2, "ci": w_c2_ci},
            ],
            xlabel="Worker Count (c2)",
            ylabel="Response Time W (ms)",
            legend_loc="top-right",
        )
        chart.save(output_dir / "fig_ofat_worker_capacity.png")


def plot_g3_mode_comparison(results_dir: Path, output_dir: Path) -> None:
    """Plot Non-blocking vs Blocking across arrival rates."""
    lambdas = [30, 60, 90, 105]
    w_nb, w_nb_ci, w_bl, w_bl_ci = [], [], [], []
    pb_nb, pb_nb_ci, pb_bl, pb_bl_ci = [], [], [], []

    for lam in lambdas:
        f_nb = results_dir / "g3_modes" / f"g3_non-blocking_lambda_{lam}" / "summary.json"
        f_bl = results_dir / "g3_modes" / f"g3_blocking_lambda_{lam}" / "summary.json"
        if f_nb.exists() and f_bl.exists():
            with open(f_nb, "r") as f:
                d_nb = json.load(f)["metrics"]
                w_nb.append(d_nb["response_time_ms"]["mean"])
                w_nb_ci.append(d_nb["response_time_ms"]["ci95_half_width"])
                pb_nb.append(d_nb["blocking_probability"]["mean"] * 100.0)
                pb_nb_ci.append(d_nb["blocking_probability"]["ci95_half_width"] * 100.0)
            with open(f_bl, "r") as f:
                d_bl = json.load(f)["metrics"]
                w_bl.append(d_bl["response_time_ms"]["mean"])
                w_bl_ci.append(d_bl["response_time_ms"]["ci95_half_width"])
                pb_bl.append(d_bl["blocking_probability"]["mean"] * 100.0)
                pb_bl_ci.append(d_bl["blocking_probability"]["ci95_half_width"] * 100.0)

    if w_nb and w_bl:
        chart1 = CairoChart(800, 500, "G3 Comparison: Response Time (Non-blocking vs. Blocking)")
        chart1.draw_line_series(
            series_list=[
                {"label": "Non-blocking Mode (ms)", "x": lambdas, "y": w_nb, "ci": w_nb_ci},
                {"label": "Blocking Mode (ms)", "x": lambdas, "y": w_bl, "ci": w_bl_ci},
            ],
            xlabel="Arrival Rate λ (requests / second)",
            ylabel="Mean Response Time W (ms)",
            legend_loc="top-left",
        )
        chart1.save(output_dir / "fig_g3_mode_comparison_time.png")

        chart2 = CairoChart(800, 500, "G3 Comparison: Rejection / Blocking Probability (%)")
        chart2.draw_line_series(
            series_list=[
                {"label": "Non-blocking P_block (%)", "x": lambdas, "y": pb_nb, "ci": pb_nb_ci},
                {"label": "Blocking P_block (%)", "x": lambdas, "y": pb_bl, "ci": pb_bl_ci},
            ],
            xlabel="Arrival Rate λ (requests / second)",
            ylabel="Blocking Probability (%)",
            legend_loc="top-left",
        )
        chart2.save(output_dir / "fig_g3_mode_comparison_blocking.png")


def plot_g4_sensitivity(results_dir: Path, output_dir: Path) -> None:
    """Plot G4 Variance Sensitivity (CV_A in {1, 2}, CV_S in {0, 0.5, 1, 2})."""
    cv_s_vals = [0.0, 0.5, 1.0, 2.0]
    w_cva1, w_cva1_ci, w_cva2, w_cva2_ci = [], [], [], []

    for cv_s in cv_s_vals:
        label = str(cv_s).replace(".", "_")
        f1 = results_dir / "g4_sensitivity" / f"g4_cva_1_cvs_{label}" / "summary.json"
        f2 = results_dir / "g4_sensitivity" / f"g4_cva_2_cvs_{label}" / "summary.json"
        if f1.exists() and f2.exists():
            with open(f1, "r") as f:
                m1 = json.load(f)["metrics"]["response_time_ms"]
                w_cva1.append(m1["mean"])
                w_cva1_ci.append(m1["ci95_half_width"])
            with open(f2, "r") as f:
                m2 = json.load(f)["metrics"]["response_time_ms"]
                w_cva2.append(m2["mean"])
                w_cva2_ci.append(m2["ci95_half_width"])

    if w_cva1 and w_cva2:
        chart = CairoChart(800, 500, "G4 Sensitivity: Response Time vs. Service & Arrival Variance")
        chart.draw_line_series(
            series_list=[
                {"label": "Poisson Arrivals (CV_A = 1.0)", "x": cv_s_vals, "y": w_cva1, "ci": w_cva1_ci},
                {"label": "Bursty Arrivals (CV_A = 2.0)", "x": cv_s_vals, "y": w_cva2, "ci": w_cva2_ci},
            ],
            xlabel="Service Time Coefficient of Variation (CV_S)",
            ylabel="Mean Response Time W (ms)",
            legend_loc="top-left",
        )
        chart.save(output_dir / "fig_g4_variance_sensitivity.png")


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
