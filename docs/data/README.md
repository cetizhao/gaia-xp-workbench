# Spectra used in the fitting-band figure

The figure shows the default 16 bands on Sz 114 and the optional 17 bands on V1098 Sco. Either scheme can be applied to both stars. The two rows at the top compare the 386–474 nm bin edges on one wavelength scale. All 13 other bands are identical. Dark points in the blue panels show the mean projected X-shooter flux in each fitted interval. Each Gaia curve is the star's DR3 mean BP/RP spectrum. The X-shooter curves show a single observing night. Both instruments are plotted in units of the same star's X-shooter mean flux density at 700–900 nm. [Figure](../fitting_bands.png)

| Star | Gaia DR3 source_id | X-shooter observation |
|---|---|---|
| V1098 Sco, G9.5, Upper Scorpius | `6245582772869338368` | 2MASS J16140792−1938292, 2024 Aug 11. ESO 5″ slit UVB and VIS products ADP.2024-08-19T10:24:03.973 and .977. |
| Sz 114, M4.8, Lupus | `5997410491550194816` | 2011 Apr 23. The Alcalá et al. author reduction, CDS files `Sz114_U.fit` and `Sz114_V.fit`. |

The Upper Scorpius example illustrates the early-type scheme. The Lupus one-to-one comparison uses Lupus members only. The narrow trough near 760 nm in the V1098 Sco ground-based spectrum coincides with the atmospheric oxygen A band. [Empey et al. (2026)](https://arxiv.org/abs/2606.19455) · [Alcalá et al. (2014) spectra at CDS](https://cdsarc.cds.unistra.fr/viz-bin/cat/J/A+A/561/A2)

The CSV gives observed flux density in W m⁻² nm⁻¹ before the figure normalization. `xshooter_1nm` averages the native flux in 1 nm display bins. `xshooter_projected` applies a wavelength-dependent Gaussian to the native pixels and samples the result every 2 nm. `gaia_dr3_mean` is the externally calibrated Gaia spectrum on the same sampling grid. A blank flux marks a missing measurement. The plotting script reads the exact fitting windows from the installed workbench. [Figure data](fitting_band_spectra.csv) · [Plotting script](../../scripts/plot_fitting_bands.py)
