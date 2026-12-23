# %% [code]
"""
Pre-flight neighbor estimator for PIRIS K-Neighbors Batching.

Estimates the safe number of nearest surface atoms per ion (k_per_ion) required
so that the fixed-size active tensor encloses the Shifted-Force cutoff sphere
(Rc) for a given atomic structure and geometry (2D, 1D, 3D, or porous).

Standalone usage:
    python estimate_batch_size.py

Import usage:
    from estimate_batch_size import estimate_safe_k_per_ion, estimate_batch_size
    k_per_ion, stats = estimate_safe_k_per_ion(positions, r_c=15.0)
"""

import numpy as np


def estimate_safe_k_per_ion(
    positions,
    r_c=15.0,
    n_probes=200,
    min_dist=2.0,
    max_dist=6.0,
    safety_factor=1.2,
    pad=5.0,
    seed=42,
):
    """
    Probes the exterior adsorption zone around `positions` and counts how many
    surface atoms lie within `r_c` of each valid probe point.

    Returns:
        k_per_ion (int): Recommended safe neighbor count per ion (with safety factor).
        stats (dict): Summary statistics (mean, min, max, n_valid_probes).
    """
    coords = np.asarray(positions, dtype=np.float32)
    if coords.ndim != 2 or coords.shape[1] != 3:
        raise ValueError("`positions` must have shape (N, 3).")

    rng = np.random.default_rng(seed)
    mins = coords.min(axis=0) - pad
    maxs = coords.max(axis=0) + pad

    min_d_sq = min_dist ** 2
    max_d_sq = max_dist ** 2
    r_c_sq = r_c ** 2

    counts = []
    max_attempts = 200
    for _ in range(max_attempts):
        candidates = rng.uniform(mins, maxs, size=(500, 3)).astype(np.float32)
        for p in candidates:
            d_sq = np.sum((coords - p) ** 2, axis=1)
            min_sq = np.min(d_sq)
            if min_d_sq <= min_sq <= max_d_sq:
                counts.append(int(np.sum(d_sq < r_c_sq)))
                if len(counts) == n_probes:
                    break
        if len(counts) == n_probes:
            break

    if not counts:
        raise RuntimeError(
            "No valid probe points found in [min_dist, max_dist]. "
            "Check structure coordinates or widen the distance range."
        )

    counts_arr = np.array(counts)
    max_observed = int(counts_arr.max())
    k_per_ion = int(np.ceil(safety_factor * max_observed))

    stats = {
        "n_atoms": int(coords.shape[0]),
        "r_c": float(r_c),
        "n_valid_probes": int(len(counts)),
        "mean_in_rc": float(counts_arr.mean()),
        "min_in_rc": int(counts_arr.min()),
        "max_in_rc": max_observed,
        "safety_factor": float(safety_factor),
        "recommended_k_per_ion": k_per_ion,
    }
    return k_per_ion, stats


def estimate_batch_size(positions, num_ions, r_c=15.0, **kwargs):
    """
    Returns the conservative total batch size k = min(N, k_per_ion * num_ions).
    """
    k_per_ion, stats = estimate_safe_k_per_ion(positions, r_c=r_c, **kwargs)
    total_k = min(stats["n_atoms"], k_per_ion * int(num_ions))
    stats["num_ions"] = int(num_ions)
    stats["recommended_batch_size"] = total_k
    stats["use_batching"] = total_k < stats["n_atoms"]
    return total_k, stats


if __name__ == "__main__":
    # Quick demo on ZnO sheet (72 atoms) and TiO2 anatase (10,368 atoms)
    a_zno = 1.863
    dx = 2.0 * a_zno * np.cos(np.deg2rad(30.0))
    dy = a_zno * np.sin(np.deg2rad(30.0))
    zno_pts = []
    for r in range(6):
        y_zn = r * (a_zno + dy)
        x_off = dx / 2.0 if r % 2 == 1 else 0.0
        for c in range(6):
            zno_pts.append((c * dx + x_off, y_zn, 0.0))
            zno_pts.append((c * dx + x_off, y_zn + a_zno, 0.0))

    a_mp, c_mp, uO = 3.784, 9.514, 0.457152
    z2 = uO - 0.25
    a1 = np.array([-0.5 * a_mp, 0.5 * a_mp, 0.5 * c_mp])
    a2 = np.array([0.5 * a_mp, -0.5 * a_mp, 0.5 * c_mp])
    a3 = np.array([0.5 * a_mp, 0.5 * a_mp, -0.5 * c_mp])
    basis = [
        np.array([0.0, 0.75 * a_mp, 0.125 * c_mp]),
        np.array([0.5 * a_mp, -0.25 * a_mp, 0.375 * c_mp]),
        np.array([0.0, 0.25 * a_mp, c_mp * z2]),
        np.array([0.5 * a_mp, 0.25 * a_mp, c_mp * (z2 - 0.25)]),
        np.array([0.0, 0.75 * a_mp, -c_mp * z2]),
        np.array([0.5 * a_mp, -0.25 * a_mp, -c_mp * (z2 - 0.25)]),
    ]
    tio2_pts = [
        b + i * a1 + j * a2 + k * a3
        for i in range(12) for j in range(12) for k in range(12) for b in basis
    ]

    for label, pts, m in [("ZnO Sheet", zno_pts, 1), ("TiO2 Anatase 12x12x12", tio2_pts, 1), ("TiO2 Anatase 12x12x12", tio2_pts, 25)]:
        total_k, info = estimate_batch_size(pts, num_ions=m, r_c=15.0)
        print(f"\n=== {label} (N={info['n_atoms']}, M={m}, Rc={info['r_c']} Å) ===")
        print(f"  Active in Rc: mean={info['mean_in_rc']:.1f}, min={info['min_in_rc']}, max={info['max_in_rc']}")
        print(f"  Recommended k_per_ion (x{info['safety_factor']}): {info['recommended_k_per_ion']}")
        print(f"  Total batch_size k: {total_k} (use_batching={info['use_batching']})")