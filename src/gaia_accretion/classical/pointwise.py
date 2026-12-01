"""在 Gaia 可测的光谱空间比较逐点连续谱与波段均值，传播同一份相关误差。"""
from dataclasses import dataclass
from functools import lru_cache

import numpy as np
from scipy.linalg import solve_triangular
from scipy.ndimage import gaussian_filter, gaussian_filter1d
from scipy.special import logsumexp, ndtr, ndtri, stdtr, stdtrit
from scipy.stats import qmc

from gaia_accretion.pseudo_xp import gaia_xp_resolving_power
from gaia_accretion.support.p2.templates import apply_ccm89_extinction
from .fang_xp_broad import broad_projection


@lru_cache(maxsize=2)
def instrument_design(wavelengths):
    # 用已发布的外标基函数确定可测方向。调用只读取 GaiaXPy 自带的标定文件。
    from contextlib import redirect_stdout
    from io import StringIO
    from gaia_accretion.covariance import design_and_merge
    try:
        with redirect_stdout(StringIO()):
            design, merge = design_and_merge(np.asarray(wavelengths))
    except ModuleNotFoundError as exc:
        if exc.name and exc.name.startswith("gaiaxpy"):
            raise ValueError("Pointwise fitting requires GaiaXPy 2.1.2 (the gaia optional dependency).") from exc
        raise
    return np.column_stack([design[b].T * merge[b][:, None] for b in ("bp", "rp")])


class Sampling:
    def __init__(self, wave, mask, windows):
        wave = np.asarray(wave, float)
        weights = broad_projection(wave, mask, windows)
        self.keep = weights[:, 1:].any(axis=1)
        self.red = weights[:, 0]
        design = instrument_design(tuple(wave))[self.keep]
        norms = np.linalg.norm(design, axis=0)
        u, values, _ = np.linalg.svd(design[:, norms > 0] / norms[norms > 0], full_matrices=False)
        self.basis = u[:, values > 1e-10 * values[0]]
        self.bands = self.basis.T @ weights[self.keep, 1:]
        self.projection = np.zeros((len(wave), 1 + self.basis.shape[1]))
        self.projection[:, 0] = self.red
        self.projection[self.keep, 1:] = self.basis
        inverse_fwhm = gaia_xp_resolving_power(wave) / wave
        resolution_coord = np.r_[0., np.cumsum(np.diff(wave) * (inverse_fwhm[:-1] + inverse_fwhm[1:]) / 2)]
        self.separations = np.abs(np.subtract.outer(resolution_coord[self.keep], resolution_coord[self.keep]))
        self.windows = windows

    def observation(self, flux, covariance, fraction, min_snr):
        # 遮蔽点可能保留 NaN，先按权重显式选取红端，再提取观测子矩阵。
        red = self.red > 0
        red_scale = self.red[red] @ flux[red]
        red_var = self.red[red] @ covariance[np.ix_(red, red)] @ self.red[red]
        if not np.isfinite(red_scale) or not np.isfinite(red_var) or red_var <= 0 or red_scale < min_snr*np.sqrt(red_var):
            raise ValueError("红端尺度或信噪比不足")
        sampled = flux[self.keep] / red_scale
        y = sampled @ self.basis
        c = covariance[np.ix_(self.keep, self.keep)] / red_scale**2
        if not np.isfinite(c).all() or not np.isfinite(sampled).all():
            raise ValueError("使用的光谱点或相关误差含非有限值")
        instrument = self.basis.T @ ((c + c.T) / 2) @ self.basis
        floor = fraction * np.maximum(np.abs(sampled), .2)
        outside = np.linalg.norm(sampled - self.basis @ y) / np.linalg.norm(sampled)
        return dict(y=y, instrument=instrument, floor=floor, red_scale=red_scale,
                    red_snr=red_scale/np.sqrt(red_var), outside_fraction=outside)

    def transforms(self, obs, lengths):
        arms = {}
        for length in lengths:
            # 模板及响应误差的相关长度以近似的一倍仪器 FWHM 为单位。
            discrepancy = np.outer(obs["floor"], obs["floor"]) * np.exp(-self.separations / length)
            cov = obs["instrument"] + self.basis.T @ discrepancy @ self.basis
            for label, proj in (("bands", self.bands), ("points", np.eye(len(cov)))):
                marginal = proj.T @ cov @ proj
                lower = np.linalg.cholesky((marginal + marginal.T) / 2)
                whitener = solve_triangular(lower, proj.T, lower=True).T
                arms[length, label] = (whitener, obs["y"] @ whitener)
        return arms


@dataclass
class Library:
    av: np.ndarray
    types: np.ndarray
    photo: np.ndarray
    slab: np.ndarray
    surface_integral: np.ndarray
    shape_cdf: np.ndarray

    @classmethod
    def build(cls, model, sampling, max_av, min_av=0.):
        av = np.linspace(min_av, max_av, int(np.ceil((max_av-min_av) / .025)) + 1)
        types = np.asarray(model.fang["spt_num"])
        keep = (types >= 40) & (types <= 78)
        proj = sampling.projection
        response = model.response.T @ proj
        shape = (len(av), len(model.dense_slab), proj.shape[1])
        slabs = np.empty(shape)
        photos = np.empty((len(av), sum(keep), proj.shape[1]))
        for i, v in enumerate(av):
            p_ext = apply_ccm89_extinction(model.wave, np.ones_like(model.wave), v, model.rv)["flux"]
            s_ext = apply_ccm89_extinction(model.dense_wave, np.ones_like(model.dense_wave), v, model.rv)["flux"]
            photos[i] = model.fang["flux"][keep] @ (p_ext[:, None] * proj)
            slabs[i] = model.dense_slab @ (s_ext[:, None] * response)
        return cls(av, types[keep], photos, slabs, model.slab_integral, np.cumsum(model.shape_prior))


def prior_values(unit, prior):
    if prior is None:
        return 40. + 38.*unit[:, 0], 3.*unit[:, 1]
    spt, av = prior
    def truncated(u, center, sigma, lo, hi):
        a, b = ndtr((np.array([lo, hi]) - center) / sigma)
        return center + sigma * ndtri(a + (b-a) * u)
    return (truncated(unit[:, 0], spt, .5, max(40., spt-2.), min(78., spt+2.)),
            truncated(unit[:, 1], av, .25, max(0., av-.6), av+.6))


def importance_coordinates(draws, proposal):
    if proposal is None:
        return draws[:, :2], np.zeros(len(draws))
    # 将二维均匀抽样映射到先导运行给出的连续分段常数密度，同时保留严格的权重修正。
    n = len(proposal)
    row_mass = proposal.sum(axis=1)
    row_cdf = np.r_[0., row_mass.cumsum()]
    i = np.searchsorted(row_cdf[1:], draws[:, 0]).clip(max=n-1)
    row_frac = (draws[:, 0]-row_cdf[i]) / row_mass[i]
    col_cdf = np.column_stack((np.zeros(n), np.cumsum(proposal, axis=1)/row_mass[:, None]))
    j = np.sum(draws[:, 1, None] > col_cdf[i, 1:], axis=1).clip(max=n-1)
    col_frac = (draws[:, 1]-col_cdf[i, j]) * row_mass[i] / proposal[i, j]
    unit = np.column_stack(((i+row_frac)/n, (j+col_frac)/n))
    return unit, -np.log(proposal[i, j] * n**2)


def amplitude_terms(photo, positive, target, nu, bounds, quantile):
    d = len(target)
    df = nu + d - 1
    norm_y = target @ target
    logs, amplitude = [], None
    for vectors, sample_amplitude in ((photo, False), (positive, True)):
        norm = np.einsum("ij,ij->i", vectors, vectors)
        cross = vectors @ target
        center = cross / norm
        chi = np.maximum(norm_y - center * cross, 0.)
        width = np.sqrt((nu + chi) / (norm * df))
        lo, hi = (bounds[0]-center)/width, (bounds[1]-center)/width
        # 对正尾使用生存函数形式，避免两个接近 1 的 CDF 相减。
        right = lo > 0
        start = stdtr(df, np.where(right, -hi, lo))
        stop = stdtr(df, np.where(right, -lo, hi))
        mass = np.maximum(stop-start, np.finfo(float).tiny)
        logs.append(np.log(mass*width) - .5*(df+1)*np.log1p(chi/nu))
        if sample_amplitude and quantile is not None:
            prob = np.clip(start + mass * np.where(right, 1.-quantile, quantile), 1e-15, 1.-1e-15)
            dev = stdtrit(df, prob)
            amplitude = np.clip(center + width*np.where(right, -dev, dev), *bounds)
    return logs[0], logs[1], amplitude


def node_index(grid, values):
    i = np.searchsorted(grid, values, side="right").clip(1, len(grid)-1) - 1
    return i, (values-grid[i]) / (grid[i+1]-grid[i])


class PairedFit:
    def __init__(self, library, obs, transforms, cfg):
        self.lib, self.obs, self.cfg = library, obs, cfg
        self.arms = list(transforms)
        self.targets = [transforms[k][1] for k in self.arms]
        self.ends = np.r_[0, np.cumsum([len(t) for t in self.targets])]
        transform = np.column_stack([transforms[k][0] for k in self.arms])
        # 同一份光球和 slab 同时投影到各方案，只对有效的 Gaia 光谱方向白化。
        self.photo = library.photo[:, :, 1:] @ transform
        self.slab = library.slab[:, :, 1:] @ transform

    def excess_coordinates(self, draws, density):
        if density is None:
            which = np.searchsorted(self.lib.shape_cdf, draws[:,3]).clip(max=len(self.lib.shape_cdf)-1)
            return which, draws[:,2], np.zeros(len(draws))
        # 正分支按实际离散 slab 身份和连续 log r 抽样，稀有形状仍保留原先验的支持。
        mass = density.sum(axis=1)
        n = density.shape[1]
        which = np.searchsorted(mass.cumsum(), draws[:,3]).clip(max=len(mass)-1)
        cdf = np.column_stack([np.zeros(len(mass)), np.cumsum(density, axis=1)/mass[:,None]])
        j = np.sum(draws[:,2,None] > cdf[which,1:], axis=1).clip(max=n-1)
        frac = (draws[:,2]-cdf[which,j]) * mass[which] / density[which,j]
        shape_prior = np.diff(np.r_[0., self.lib.shape_cdf])
        return which, (j+frac)/n, np.log(shape_prior[which] / (n*density[which,j]))

    def evaluate(self, draws, prior, proposal=None, physical=True):
        coord_density, excess_density = (None, None) if proposal is None else proposal
        unit, correction = importance_coordinates(draws, coord_density)
        spt, av = prior_values(unit, prior)
        rlo, rhi = np.log10(self.cfg["r_limits"])
        which, rfrac, excess_correction = self.excess_coordinates(draws, excess_density)
        r = 10**(rlo + rfrac*(rhi-rlo))
        a, v = node_index(self.lib.av, av)
        i, t = node_index(self.lib.types, spt)
        out = np.empty((len(self.arms), 3, len(draws)))
        # 按消光节点访问库，减少在一千多个连续谱形状之间的内存跳转。
        order = np.argsort(a, kind="stable")
        for block in np.array_split(order, max(1, int(np.ceil(len(order)/2048)))):
            ai, ti, si = a[block], i[block], which[block]
            vv, tt = v[block], t[block]
            pweights = ((1-vv)*(1-tt), (1-vv)*tt, vv*(1-tt), vv*tt)
            p = np.zeros((len(block), self.ends[-1]))
            pr = np.zeros(len(block))
            for (da, dt), weight in zip(((0,0), (0,1), (1,0), (1,1)), pweights):
                p += self.photo[ai+da, ti+dt] * weight[:, None]
                pr += self.lib.photo[ai+da, ti+dt, 0] * weight
            sr = (1-vv)*self.lib.slab[ai, si, 0] + vv*self.lib.slab[ai+1, si, 0]
            s = self.slab[ai, si] * (1-vv[:, None]) + self.slab[ai+1, si] * vv[:, None]
            p /= pr[:, None]
            rb = r[block]
            m = (p + (rb/sr)[:, None]*s) / (1+rb[:, None])
            for j, target in enumerate(self.targets):
                sl = slice(self.ends[j], self.ends[j+1])
                z, pos, amp = amplitude_terms(p[:, sl], m[:, sl], target, self.cfg["degrees_of_freedom"],
                    self.cfg["total_red_scale_limits"], draws[block, 4] if physical else None)
                out[j, 0, block] = z + correction[block] + np.log(self.cfg["zero_prior_weight"])
                out[j, 1, block] = (pos + correction[block] + excess_correction[block] +
                                    np.log1p(-self.cfg["zero_prior_weight"]))
                if physical:
                    out[j, 2, block] = self.obs["red_scale"] * amp*rb/(1+rb) * self.lib.surface_integral[si]/sr
        return (unit, which, rfrac), (spt, av, r), out

    def posterior(self, prior=None, power=16, seeds=(1117, 3209, 5711, 7919)):
        # 先导样本只确定积分提议，不参与最后打分。两个参数分支和两种分辨率共用提议。
        proposal = None
        shape_prior = np.diff(np.r_[0., self.lib.shape_cdf])
        for pilot_seed in (20261130, 7193):
            pilot = qmc.Sobol(5, scramble=True, seed=pilot_seed).random_base2(15)
            (unit, which, rfrac), _, initial = self.evaluate(pilot, prior, proposal, physical=False)
            n, nr = 48, 36
            density = np.zeros((n,n))
            excess = np.zeros((len(shape_prior),nr))
            for arm in initial:
                for branch, logs in enumerate(arm[:2]):
                    weights = np.exp(logs - logsumexp(logs))
                    density += np.histogram2d(*unit.T, bins=n, range=((0,1),(0,1)), weights=weights)[0]
                    if branch == 1:
                        np.add.at(excess, (which, (rfrac*nr).astype(int).clip(0,nr-1)), weights)
            density = gaussian_filter(density, .8, mode="reflect")
            excess = gaussian_filter1d(excess, .9, axis=1, mode="reflect")
            excess /= excess.sum()
            proposal = (.12/n**2 + .88*density/density.sum(),
                        .18*shape_prior[:,None]/nr + .15*shape_prior[:,None]*excess.sum(axis=0) + .67*excess)
        values, outputs = [], []
        for seed in seeds:
            draw = qmc.Sobol(5, scramble=True, seed=seed).random_base2(power)
            _, pars, out = self.evaluate(draw, prior, proposal)
            values.append(np.array(pars))
            outputs.append(out)
        pars = np.concatenate(values, axis=1)
        all_arms = np.concatenate(outputs, axis=2)
        res = {}
        for j, arm in enumerate(self.arms):
            result = summarize(pars, all_arms[j])
            part = np.tile(np.arange(2**power) < 2**(power-1), len(seeds))
            half = summarize(pars[:, part], all_arms[j][:, part])
            reps = [summarize(p, o[j]) for p, o in zip(values, outputs)]
            result.update(half_full_spt=abs(result["spt"][1]-half["spt"][1]),
                          half_full_p_zero=abs(result["p_zero"]-half["p_zero"]),
                          half_full_facc95_dex=log_difference(result["facc_w_m2"][3], half["facc_w_m2"][3]),
                          scramble_spt_sd=float(np.std([x["spt"][1] for x in reps], ddof=1)))
            res[arm] = result
        return res


def log_difference(x, y):
    return abs(np.log10(x/y)) if min(x, y) > 0 else (0. if max(x,y)==0 else None)


def weighted_quantile(x, weights, levels):
    order = np.argsort(x)
    total = np.cumsum(weights[order])
    return x[order[np.searchsorted(total, np.clip(levels,0,1)*total[-1]).clip(max=len(order)-1)]]


def summarize(pars, output):
    log_zero, log_pos, flux = output
    norm = np.logaddexp(logsumexp(log_zero), logsumexp(log_pos))
    wz, wp = np.exp(log_zero-norm), np.exp(log_pos-norm)
    pzero = float(np.clip(wz.sum(), 0, 1))
    levels = np.array([.16,.5,.84,.95])
    def mixture(values):
        conditional = np.clip((levels-pzero) / max(wp.sum(), 1e-300), 0, 1)
        return np.where(levels <= pzero, 0., weighted_quantile(values, wp, conditional)).tolist()
    return dict(spt=weighted_quantile(pars[0], wz+wp, levels).tolist(),
                av_mag=weighted_quantile(pars[1], wz+wp, levels).tolist(),
                r_red=mixture(pars[2]), facc_w_m2=mixture(flux), p_zero=pzero,
                ess_mixture=float(1./np.sum((wp+wz)**2)),
                ess_positive=float(1./np.sum(np.exp(log_pos-logsumexp(log_pos))**2)))
