"""绘制程序实际使用的两套波段。上图给出全范围，下图标注每个蓝端波段的边界。"""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle

from gaia_accretion.classical.spectral_bands import BAND_SETS


def main():
    schemes = [("blue17", "F0 to earlier than K4", "#176778"),
               ("broad16", "K4 through M8", "#a1502e")]
    fig, axes = plt.subplots(2, 1, figsize=(12.3, 5.9))
    fig.subplots_adjust(left=.208, right=.977, top=.84, bottom=.15, hspace=.92)
    fig.text(.065, .938, "Gaia XP continuum fitting bands by spectral type",
             fontsize=20, weight="semibold", color="#182530")
    for ax, (xmin, xmax), title in zip(axes, [(332, 995), (333, 477)],
              ["Full wavelength range", "Blue continuum around the Balmer jump"]):
        ax.set(xlim=(xmin, xmax), ylim=(-.5, 1.55), yticks=[1, 0])
        ax.set_yticklabels([s[1] + "\n" + str(len(BAND_SETS[s[0]])) + " bands" for s in schemes],
                           fontsize=10, linespacing=1.4)
        ax.set_title(title, fontsize=13, weight="semibold", loc="left", pad=12)
        ax.spines[["top", "left", "right"]].set_visible(False)
        ax.spines["bottom"].set_color("#859099")
        ax.tick_params(axis="y", length=0, pad=10)
        ax.tick_params(axis="x", color="#859099", labelsize=9)
        for y, (key, label, color) in zip([1, 0], schemes):
            for idx, (lo, hi) in enumerate(BAND_SETS[key]):
                if lo >= xmax or hi <= xmin:
                    continue
                ax.add_patch(Rectangle((lo, y-.255), hi-lo, .51, facecolor=color,
                                       alpha=.84 if idx % 2 == 0 else 1., edgecolor="white", linewidth=1.0))
                if xmax < 500 and hi <= xmax:
                    ax.text((lo+hi)/2, y, f"{lo:g}–{hi:g}", ha="center", va="center",
                            fontsize=9, color="white", weight="medium")
        ax.set_xlabel("Wavelength (nm)", fontsize=10, labelpad=5)
    common_red = sorted({w for lo, hi in BAND_SETS["broad16"] if lo >= 474 for w in (lo, hi)})
    axes[0].set_xticks([340, 364, 386, 444, *common_red])
    for tick in axes[0].get_xticklabels():
        tick.set_rotation(40)
        tick.set_ha("right")
    axes[0].text(656, .51, "Hα", fontsize=9, ha="center", va="center", color="#687179")
    axes[1].set_xticks([340, 364, 386, 408, 430, 452, 474])
    axes[1].axvline(364.6, ls="--", lw=1, color="#485766", zorder=0)
    axes[1].text(365.7, 1.38, "Balmer edge 364.6 nm", fontsize=9, color="#485766")
    fig.text(.065, .044, "Each rectangle is one mean flux density. Both schemes use the same wavelength coverage. "
             "Only the subdivision of 386–474 nm changes.", fontsize=10, color="#394e5b")
    out = Path(__file__).resolve().parents[1] / "docs"
    fig.savefig(out / "fitting_bands.png", dpi=176, facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    main()
