import io
import matplotlib
matplotlib.use("Agg")
from matplotlib.figure import Figure
from matplotlib.backends.backend_agg import FigureCanvasAgg
import matplotlib.patches as mpatches
import matplotlib.ticker as ticker

# NOTE: Severity color hex values below must be kept in lockstep with
# CSS severity color definitions in backend/apps/render/templates/preview.css.
SEVERITY_COLORS = {
    "critical": "#C00000",
    "high": "#FF0000",
    "medium": "#FFC000",
    "low": "#00B050",
    "info": "#0070C0",
}

SEVERITY_LABELS = {
    "critical": "Critical",
    "high": "High",
    "medium": "Medium",
    "low": "Low",
    "info": "Informational",
}

ORDER = ["critical", "high", "medium", "low", "info"]


def generate_severity_chart(severity_counts: dict) -> bytes:
    """
    severity_counts: {"critical": int, "high": int, "medium": int,
                       "low": int, "info": int}

    Returns: raw PNG image bytes matching Vulnerability Distribution Overview specification.
    """
    categories = ORDER
    labels = [SEVERITY_LABELS[c] for c in categories]
    counts = [int((severity_counts or {}).get(c, 0)) for c in categories]
    colors = [SEVERITY_COLORS[c] for c in categories]

    # Create figure with 6.2 x 4.2 inches ratio at 150 dpi
    fig = Figure(figsize=(6.2, 4.2), dpi=150)
    canvas = FigureCanvasAgg(fig)
    ax = fig.add_subplot(111)

    # Set white background matching report page
    fig.patch.set_facecolor("white")
    ax.set_facecolor("white")

    # Title
    ax.set_title("Vulnerability Distribution Overview", fontsize=12, fontweight="bold", pad=15, color="#333333")

    # Bars
    x = range(len(labels))
    bars = ax.bar(x, counts, color=colors, width=0.45, zorder=3)

    # Grid
    ax.set_axisbelow(True)
    ax.grid(axis="y", linestyle="-", color="#E5E5E5", alpha=0.8, zorder=1)

    # Y-axis limits and tick formatting
    max_count = max(counts) if counts else 0
    upper_lim = max(max_count + 2, 6)
    ax.set_ylim(0, upper_lim)
    ax.yaxis.set_major_locator(ticker.MaxNLocator(integer=True))
    ax.tick_params(axis="y", colors="#555555", labelsize=9)
    ax.tick_params(axis="x", length=0, labelsize=9.5, colors="#333333")

    # Spines
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["left"].set_visible(False)
    ax.spines["bottom"].set_color("#CCCCCC")
    ax.spines["bottom"].set_linewidth(1.0)

    # X-tick locations and labels
    ax.set_xticks(list(x))
    ax.set_xticklabels(labels, fontweight="normal")

    # Value text on/above bars
    for bar, count in zip(bars, counts):
        if count > 0:
            yval = bar.get_height()
            text_y = yval - (upper_lim * 0.08) if yval > (upper_lim * 0.15) else yval + (upper_lim * 0.02)
            text_color = "white" if yval > (upper_lim * 0.15) else "#333333"
            ax.text(
                bar.get_x() + bar.get_width() / 2.0,
                text_y,
                str(count),
                ha="center",
                va="center" if yval > (upper_lim * 0.15) else "bottom",
                fontsize=9.5,
                fontweight="bold",
                color=text_color,
                zorder=4
            )
        else:
            ax.text(
                bar.get_x() + bar.get_width() / 2.0,
                upper_lim * 0.02,
                "0",
                ha="center",
                va="bottom",
                fontsize=9.5,
                fontweight="normal",
                color="#555555",
                zorder=4
            )

    # Legend at bottom
    legend_patches = [
        mpatches.Patch(color=SEVERITY_COLORS[c], label=SEVERITY_LABELS[c])
        for c in categories
    ]
    ax.legend(
        handles=legend_patches,
        loc="lower center",
        bbox_to_anchor=(0.5, -0.22),
        ncol=5,
        frameon=False,
        fontsize=8.5,
        handlelength=0.9,
        handleheight=0.9,
        labelspacing=0.2,
        columnspacing=1.0
    )

    fig.tight_layout()

    buf = io.BytesIO()
    fig.savefig(
        buf,
        format="png",
        dpi=150,
        bbox_inches="tight",
        facecolor=fig.get_facecolor(),
        edgecolor="none",
    )
    buf.seek(0)
    return buf.getvalue()
