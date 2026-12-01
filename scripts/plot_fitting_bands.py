"""在两颗有实测 Gaia 和 X-shooter 光谱的年轻星上标出实际拟合区间。"""
import csv
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import Rectangle
import numpy as np

from gaia_accretion.classical.spectral_bands import BAND_SETS


DOCS = Path(__file__).resolve().parents[1] / "docs"
STYLES = {"xshooter_1nm": ("#76736f", .75, "-", "X-shooter  ·  1 nm display bins"),
          "xshooter_projected": ("#c2601b", 1.55, "--", "X-shooter  ·  projected to XP resolution"),
          "gaia_dr3_mean": ("#15597b", 1.45, "-", "Gaia DR3  ·  observed mean XP")}
COMMON = set(BAND_SETS["blue17"]) & set(BAND_SETS["broad16"])
COLOURS = {"blue17": ("#246879", "#417f8c"), "broad16": ("#935136", "#a56442")}
LIGHT = {"blue17": ("#c0dddd", "#ddeded"), "broad16": ("#e8cbba", "#f4e1d4")}


def compare_blue_bins(fig, examples):
    """在同一线性波长轴上画两种分箱，矩形边缘直接取自拟合配置。"""
    ax = fig.add_axes([.235,.724,.739,.148])
    ax.set(xlim=(338,475.5), ylim=(0,2))
    ax.set_axis_off()
    for i, (_, scheme, _, group, _) in enumerate(examples):
        y = 1.40 - .93*i
        ax.text(337, y, f"{group}   ·   {len(BAND_SETS[scheme])} bands", ha="right", va="center",
                fontsize=10.5, color="#253e46")
        for j, (lo, hi) in enumerate(BAND_SETS[scheme]):
            if hi > 474:
                continue
            shared = (lo, hi) in COMMON
            colour = "#e1e7e8" if shared else COLOURS[scheme][j % 2]
            ax.add_patch(Rectangle((lo,y-.33),hi-lo,.66,facecolor=colour,edgecolor="white",lw=1.5))
            ax.text((lo+hi)/2,y,f"{lo:g}–{hi:g}",ha="center",va="center",fontsize=10,
                    color="#263f47" if shared else "white")
    ax.text(375,.94,"excluded",ha="center",va="center",color="#66737a",fontsize=8.8)


def main():
    with (DOCS/"data/fitting_band_spectra.csv").open(encoding="utf-8", newline="") as stream:
        records = list(csv.DictReader(stream))
    examples = [("Sz 114", "broad16", "Sz 114  ·  M4.8", "Default", "2011 Apr 23"),
                ("V1098 Sco", "blue17", "V1098 Sco  ·  G9.5", "Optional", "2024 Aug 11")]
    fig, axes = plt.subplots(2,2,figsize=(13.,8.85),gridspec_kw={"width_ratios":[1.62,1.]})
    fig.subplots_adjust(left=.076,right=.984,bottom=.154,top=.596,hspace=.58,wspace=.14)
    fig.text(.075,.948,"Gaia XP continuum fitting bands",fontsize=20,weight="semibold",color="#182c38")
    fig.text(.076,.904,"The F0–M8 default uses 16 bands. The 17-band option subdivides the same 386–474 nm interval more finely.",fontsize=12)
    fig.text(.076,.865,"Wavelength in nm",fontsize=9,color="#54646c")
    compare_blue_bins(fig, examples)
    handles = [Line2D([],[],color=c,lw=w,ls=ls,label=t) for c,w,ls,t in STYLES.values()]
    handles.append(Line2D([],[],marker="o",ms=4.6,mfc="#302e31",mec="white",ls="",
                          label="Band mean of projected X-shooter"))
    fig.legend(handles=handles,loc="upper left",bbox_to_anchor=(.069,.69),frameon=False,ncol=4,
               fontsize=9.1,columnspacing=1.5,handlelength=2.35)
    for i,(name,scheme,title,range_text,date) in enumerate(examples):
        spectra={}
        for key in STYLES:
            samples=[(float(r["wave_nm"]),float(r["flux_w_m2_nm"]) if r["flux_w_m2_nm"] else np.nan)
                     for r in records if r["star"]==name and r["series"]==key]
            spectra[key]=np.asarray(samples).T
        wx,fx=spectra["xshooter_projected"]
        red=fx[(wx>=700)&(wx<=900)].mean()
        windows=BAND_SETS[scheme]
        for j,(ax,limits) in enumerate(zip(axes[i],((334,990),(334,477)))):
            for k,(lo,hi) in enumerate(windows):
                if hi<limits[0] or lo>limits[1]:
                    continue
                shared = (lo,hi) in COMMON
                fill = ("#e3e9e9", "#edf1f1")[k%2] if shared else LIGHT[scheme][k%2]
                ax.axvspan(lo,hi,color=fill,lw=0,zorder=-2)
                for edge in (lo,hi):
                    ax.axvline(edge,color="white" if shared else COLOURS[scheme][0],lw=.65,zorder=-1)
            for key,(co,lw,ls,_) in STYLES.items():
                w,f=spectra[key]
                ax.plot(w,f/red,color=co,lw=lw,ls=ls,zorder=2 if key!="xshooter_1nm" else 1)
            visible=[f[(w>=limits[0])&(w<=limits[1])]/red for w,f in spectra.values()]
            ax.set(xlim=limits,ylim=(0,np.nanmax(np.concatenate(visible))*1.08))
            ax.spines[["top","right"]].set_visible(False)
            ax.tick_params(labelsize=8.6,length=3,color="#667781")
            if j==0:
                ax.set_title(f"{title}   |   {range_text}, {len(windows)} bands",loc="left",fontsize=11.8,pad=7)
                ax.set_ylabel("Relative flux density",fontsize=9.5)
                ax.set_xticks([340,400,500,600,700,800,900,986])
                ax.text(.016,.94,f"X-shooter  {date}",transform=ax.transAxes,fontsize=8.3,color="#39424a",va="top")
                ax.annotate("Hα",xy=(656.3,.94),xycoords=("data","axes fraction"),
                            xytext=(5,-2),textcoords="offset points",fontsize=8.1,color="#53616a")
            else:
                nblue = sum((lo,hi) not in COMMON for lo,hi in windows)
                ax.set_title(f"Blue continuum   ·   {nblue} bands at 386–474 nm",loc="left",fontsize=11.2,pad=7)
                bounds=sorted({v for a,b in windows if b<=474 for v in (a,b)})
                ax.set_xticks(bounds)
                for lo,hi in windows:
                    if hi <= 474:
                        take=(wx>=lo)&(wx<hi)&np.isfinite(fx)
                        ax.plot((lo+hi)/2,np.mean(fx[take])/red,marker="o",ms=4.6,mfc="#302e31",
                                mec="white",mew=.6,zorder=4)
                ax.axvline(364.6,color="#47525b",ls=":",lw=1)
                ax.text(.23,.93,"Balmer edge",transform=ax.transAxes,fontsize=8.2,va="top",color="#48565b")
            if i==1:
                ax.set_xlabel("Wavelength (nm)",fontsize=9.7)
    fig.text(.076,.077,"Each shaded interval contributes one mean flux density. Grey intervals are shared. "
             "From 474 nm onward their edges are 474, 514, 554, 594, 634  |  678, 710, 746, 786, 826, 866, 906, 946, 986 nm.",fontsize=8.45)
    fig.text(.076,.042,"Gaia and X-shooter observed at different times. All curves for each star use its projected "
             "X-shooter mean at 700–900 nm as the flux unit. Dark points show band means in the two blue panels.",fontsize=8.45)
    fig.savefig(DOCS/"fitting_bands.png",dpi=178,facecolor="white")
    plt.close(fig)


if __name__=="__main__":
    main()
