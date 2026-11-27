"""在两颗有实测 Gaia 和 X-shooter 光谱的年轻星上标出实际拟合区间。"""
import csv
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
import numpy as np

from gaia_accretion.classical.spectral_bands import BAND_SETS


DOCS = Path(__file__).resolve().parents[1] / "docs"
STYLES = {"xshooter_1nm": ("#76736f", .75, "-", "X-shooter  ·  1 nm display bins"),
          "xshooter_projected": ("#c2601b", 1.55, "--", "X-shooter  ·  projected to XP resolution"),
          "gaia_dr3_mean": ("#15597b", 1.45, "-", "Gaia DR3  ·  observed mean XP")}


def main():
    with (DOCS/"data/fitting_band_spectra.csv").open(encoding="utf-8", newline="") as stream:
        records = list(csv.DictReader(stream))
    examples = [("V1098 Sco", "blue17", "V1098 Sco  ·  G9.5", "F0 to earlier than K4", "2024 Aug 11"),
                ("Sz 114", "broad16", "Sz 114  ·  M4.8", "K4 through M8", "2011 Apr 23")]
    fig, axes = plt.subplots(2,2,figsize=(12.8,7.2),gridspec_kw={"width_ratios":[1.77,1.]})
    fig.subplots_adjust(left=.076,right=.985,bottom=.18,top=.802,hspace=.55,wspace=.155)
    fig.text(.076,.947,"Where the continuum is fitted",fontsize=19,weight="semibold",color="#182c38")
    handles = [Line2D([],[],color=c,lw=w,ls=ls,label=t) for c,w,ls,t in STYLES.values()]
    handles.append(Patch(facecolor="#d4e8e5",label="Fitted intervals"))
    fig.legend(handles=handles,loc="upper left",bbox_to_anchor=(.07,.919),frameon=False,ncol=4,
               fontsize=9.1,columnspacing=1.7,handlelength=2.5)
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
                ax.axvspan(lo,hi,color=("#d5e8e5" if k%2==0 else "#e6f1ef"),lw=0,zorder=-2)
                for edge in (lo,hi):
                    ax.axvline(edge,color="white",lw=.65,zorder=-1)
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
                ax.set_title("Blue continuum",loc="left",fontsize=11.2,pad=7)
                bounds=sorted({v for a,b in windows if b<=474 for v in (a,b)})
                ax.set_xticks(bounds)
                ax.axvline(364.6,color="#47525b",ls=":",lw=1)
                ax.text(.23,.93,"Balmer edge",transform=ax.transAxes,fontsize=8.2,va="top",color="#48565b")
            if i==1:
                ax.set_xlabel("Wavelength (nm)",fontsize=9.7)
    fig.text(.076,.088,"Each shaded interval supplies one mean flux density. White gaps are excluded. "
             "Both spectra of each star share its X-shooter mean at 700–900 nm as the flux unit.",fontsize=8.8)
    fig.text(.076,.055,"Common intervals beyond 474 nm have edges at 474, 514, 554, 594, 634  |  "
             "678, 710, 746, 786, 826, 866, 906, 946 and 986 nm. "
             "Gaia and X-shooter observed at different times.",fontsize=8.8)
    fig.savefig(DOCS/"fitting_bands.png",dpi=178,facecolor="white")
    plt.close(fig)


if __name__=="__main__":
    main()
