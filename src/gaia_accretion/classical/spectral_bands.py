"""Gaia XP 选窗由外部光谱型确定，整个参数积分使用同一组观测量。"""
import math
import re
from numbers import Real


# 两套方案覆盖相同波长；仅改变 386–474 nm 的分箱。
BALMER_BLUE = ((340., 364.),)
OPTICAL_RED = (
    (474., 514.), (514., 554.), (554., 594.), (594., 634.),
    (678., 710.), (710., 746.), (746., 786.), (786., 826.),
    (826., 866.), (866., 906.), (906., 946.), (946., 986.),
)
BROAD16 = BALMER_BLUE + ((386., 414.), (414., 444.), (444., 474.)) + OPTICAL_RED
BLUE17 = BALMER_BLUE + ((386., 408.), (408., 430.), (430., 452.), (452., 474.)) + OPTICAL_RED
BAND_SETS = {"broad16": BROAD16, "blue17": BLUE17}
# Fang 编码 O0=10、F0=40、K0=60、M0=70。
CLASSES = "OBAFGKMLTY"


def parse_spectral_type(value):
    """接受单一 MK 亚型及常见光度级，避免把双星或范围静默当成单星。"""
    if isinstance(value, str):
        token = value.strip().upper()
        match = re.fullmatch(r"([OBAFGKMLTY])\s*([0-9](?:\.\d+)?)\s*(?:III|IV|V)?", token)
        if match:
            return 10. * (CLASSES.index(match[1]) + 1) + float(match[2])
    elif isinstance(value, Real) and not isinstance(value, bool) and math.isfinite(value):
        if 10 <= value < 110:
            return float(value)
    raise ValueError("Give a single spectral subtype such as K2 or M3.5. Resolve uncertain or composite classifications first.")


def metadata_spt(meta):
    values = [parse_spectral_type(meta[key]) for key in ("spt_num", "spectral_type") if meta.get(key) is not None]
    if not values:
        raise ValueError("Supply spectral_type (for example M3.5) or a numeric spt_num with its source.")
    if len(values) == 2 and not math.isclose(*values, abs_tol=1e-8, rel_tol=0):
        raise ValueError("spectral_type and spt_num disagree.")
    return values[0]


def fitting_strategy(spt, bands="auto", spt_mode="joint"):
    spt = parse_spectral_type(spt)
    if bands not in ("auto", *BAND_SETS) or spt_mode not in ("fixed", "joint"):
        raise ValueError("Bands must be auto, broad16 or blue17. Spectral-type treatment must be fixed or joint.")
    base = int(spt // 10)
    plan = dict(spectral_type=f"{CLASSES[base-1]}{spt-10*base:g}", spt_num=spt, band_request=bands,
                spt_mode=spt_mode, band_set=None, fit_windows_nm=[], spt_support=[], spt_sigma=None)
    # 热星与极晚型星也得到适用的方法说明，无合适光球时不外推吸积量。
    if spt < 40:
        return dict(plan, route="hot_star", reason="Use a hot-star photosphere with independent temperature, gravity and reddening, then assess the Balmer excess with a hot-star accretion model.")
    if spt > 78:
        return dict(plan, route="cool_atmosphere", reason="Use a young, low-gravity photosphere covering this subtype and check the optical excess against chromospheric emission. The Fang grid ends at M8.")
    selected = ("blue17" if spt < 64 else "broad16") if bands == "auto" else bands
    windows = [list(pair) for pair in BAND_SETS[selected]]
    reason = ("Four bands between 386 and 474 nm sample the blue spectral shape."
              if selected == "blue17" else "Sixteen broad bands sample the blue excess and the red photospheric features.")
    support = [spt, spt] if spt_mode == "fixed" else [max(40., spt-2.), min(78., spt+2.)]
    return dict(plan, route="xp_continuum", reason=reason, band_set=selected, fit_windows_nm=windows,
                spt_support=support, spt_sigma=0.5 if spt_mode == "joint" else 0.)
