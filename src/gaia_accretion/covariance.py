"""GaiaXPy 的 DR3 外标设计矩阵及 BP/RP 重叠区权重。"""
import numpy as np


def design_and_merge(wave):
    import gaiaxpy.calibrator.calibrator as calibrator
    from gaiaxpy.core.satellite import BANDS
    objects, weights = calibrator.__generate_xp_matrices_and_merge("calibrator", wave, "v375wi", "v142r")
    return ({str(b): objects[b].get_design_matrix() for b in BANDS},
            {str(b): np.asarray(weights[b]) for b in BANDS})
