"""单谱可选入口：在相同协方差和先验下输出逐点与分段的光球、消光和吸积结果。"""
from importlib.metadata import version
from pathlib import Path

import numpy as np
from threadpoolctl import threadpool_limits

from . import pointwise, xp_workbench as work
from .fang_xp_broad import FangXPBroadModel


def integration_flags(row):
    facc_shift = row["half_full_facc95_dex"]
    checks = {"half_full_spt_gt_0.1": row["half_full_spt"] > .1,
              "scramble_spt_sd_gt_0.2": row["scramble_spt_sd"] > .2,
              "half_full_p_zero_gt_0.025": row["half_full_p_zero"] > .025,
              "positive_ess_lt_150": row["ess_positive"] < 150,
              "facc95_zero_crossing_or_shift_gt_0.1_dex": facc_shift is None or facc_shift > .1}
    return [name for name, triggered in checks.items() if triggered]


def compare(spectrum, output, *, bands="auto", priors="catalogue", length=1.):
    if priors not in ("catalogue", "blind") or length not in (.5, 1., 2.):
        raise ValueError("Select catalogue/blind priors and a correlation length of 0.5, 1 or 2 resolution elements.")
    selected = "blue17" if priors == "blind" and bands == "auto" else bands
    check = work.inspect(spectrum, selected, "joint")
    if not check["ready_for_fit"]:
        raise ValueError(" / ".join(check["blockers"]))
    cfg, cfg_path = work.profile()
    meta = spectrum.metadata
    plan = check["strategy"]
    chosen_prior = (meta["spt_num"], meta["av_mag"]) if priors == "catalogue" else None
    max_av = chosen_prior[1]+.6 if chosen_prior else 3.
    sample = pointwise.Sampling(spectrum.wave, spectrum.mask, plan["fit_windows_nm"])
    obs = sample.observation(spectrum.flux, spectrum.factor @ spectrum.factor.T,
                             cfg["template_fraction"], cfg["minimum_red_snr"])
    dest = work.new_directory(output)
    provenance = dict(source_id=meta["source_id"], metadata=meta, method="gaia_dr3_pointwise_paired_v1",
                      baseline_bands=plan["band_set"], windows_nm=plan["fit_windows_nm"], priors=priors,
                      spt_prior=([40.,78.] if chosen_prior is None else plan["spt_support"]),
                      av_prior_mag=([0.,3.] if chosen_prior is None else [max(0.,meta["av_mag"]-.6),max_av]),
                      template_correlation="exponential in integral of inverse approximate FWHM",
                      correlation_length_fwhm=length, mismatch_fraction=cfg["template_fraction"],
                      mismatch_floor_fraction_of_red=.01, gaiaxpy=version("GaiaXPy"), bp_model="v375wi",
                      rp_model="v142r", basis_relative_cut=1e-10, n_points=int(sample.keep.sum()),
                      supported_modes=sample.basis.shape[1], red_snr=obs["red_snr"],
                      relative_flux_outside_supported_modes=obs["outside_fraction"], initial_sobol_power=17,
                      seeds=[1117,3209,5711,7919],
                      files={str(p):work.digest(p) for p in [*spectrum.files, cfg_path, Path(pointwise.__file__)]})
    work.write_json(dest/"contract.json", provenance)
    work.write_json(dest/"status.json", {"status":"running"})
    try:
        with threadpool_limits(limits=1):
            model = FangXPBroadModel(spectrum.wave, cfg, valid_mask=spectrum.mask)
            library = pointwise.Library.build(model, sample, max_av,
                                              min_av=max(0., chosen_prior[1]-.6) if chosen_prior else 0.)
            fit = pointwise.PairedFit(library, obs, sample.transforms(obs, [length]), cfg)
            power = 17
            results = fit.posterior(chosen_prior, power=power)
            if any(integration_flags(row) for row in results.values()):
                power = 19
                results = fit.posterior(chosen_prior, power=power)
        arms = {label:results[length, label] for label in ("bands", "points")}
        for arm in arms.values():
            arm["integration_flags"] = integration_flags(arm)
        stellar = meta.get("stellar_parameters")
        if stellar:
            for arm in arms.values():
                luminosities = np.array(arm["facc_w_m2"]) * (4*np.pi*(stellar["distance_pc"]*3.085677581491367e16)**2/3.828e26)
                arm["lacc_lsun"] = luminosities.tolist()
                if "mass_msun" in stellar:
                    arm["mdot_msun_yr"] = (1.25 * luminosities * 3.828e26 * stellar["radius_rsun"]*6.957e8 /
                         (6.67430e-11*stellar["mass_msun"]*1.98847e30) * 31557600/1.98847e30).tolist()
        result = dict(source_id=meta["source_id"], quantiles=[.16,.5,.84,.95], priors=priors,
                      baseline_bands=plan["band_set"], correlation_length_fwhm=length,
                      draws_per_scramble=2**power, **arms)
        work.write_json(dest/"comparison.json", result)
        work.write_json(dest/"status.json", {"status":"complete","sha256":work.digest(dest/"comparison.json")})
    except Exception as error:
        work.write_json(dest/"status.json", {"status":"failed","error":str(error)})
        raise
    return dict(status="complete", source_id=meta["source_id"], output=str(dest), comparison=str(dest/"comparison.json"))
