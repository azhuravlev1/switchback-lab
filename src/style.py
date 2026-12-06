"""House style for static figures: paper-white, one amber accent family, graphite neutrals, direct labels."""
import matplotlib as mpl
import matplotlib.pyplot as plt
from config import FIG

INK = "#1d1d1f"        # text
GRAPHITE = "#6e6e73"   # secondary text, control
MIST = "#d2d2d7"       # grid, rules
PAPER = "#ffffff"
AMBER = "#c2410c"      # treatment / accent (AA on white)
AMBER_2 = "#f97316"
AMBER_3 = "#fdba74"
AMBER_4 = "#ffedd5"
SLATE = "#3a5a7a"      # control series where a second hue is needed (blue/orange is colour-blind safe)

SOURCE = "Source: NYC TLC High Volume FHV trip records (Sep 2025 to Sep 2026), NOAA GHCNh; Switchback Lab simulator."


def setup():
    mpl.rcParams.update({
        "font.family": "sans-serif",
        "font.sans-serif": ["Helvetica Neue", "Helvetica", "Arial", "DejaVu Sans"],
        "font.size": 10.5, "axes.titlesize": 12, "axes.titleweight": "semibold", "axes.titlelocation": "left",
        "axes.labelcolor": GRAPHITE, "axes.labelsize": 10, "axes.edgecolor": MIST, "axes.linewidth": 0.8,
        "axes.spines.top": False, "axes.spines.right": False, "axes.grid": True, "grid.color": "#ececf0", "grid.linewidth": 0.7,
        "xtick.color": GRAPHITE, "ytick.color": GRAPHITE, "xtick.labelsize": 9, "ytick.labelsize": 9,
        "xtick.major.size": 0, "ytick.major.size": 0, "legend.frameon": False, "figure.facecolor": PAPER,
        "axes.facecolor": PAPER, "savefig.facecolor": PAPER, "text.color": INK, "svg.fonttype": "none",
        "figure.dpi": 100, "lines.solid_capstyle": "round",
    })


def save(fig, name, source=SOURCE):
    fig.text(0.01, 0.005, source, fontsize=7.5, color=GRAPHITE, ha="left", va="bottom")
    fig.savefig(FIG / f"{name}.svg", bbox_inches="tight", pad_inches=0.15)
    fig.savefig(FIG / f"{name}.png", dpi=200, bbox_inches="tight", pad_inches=0.15)
    plt.close(fig)
