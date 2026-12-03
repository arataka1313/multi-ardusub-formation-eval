#!/usr/bin/env python3
# ============================================================================
#  analyze_vcrit_fit.py  —  M4-(A) v_crit(R)=vmax/(1+d/R) の打ち切り込みフィット
#
#  - collapse 点: (R, vcrit) を最小二乗。
#  - 右打ち切り点: (R, vcrit_lower_bound)。model < bound のときだけ罰則（片側 hinge）。
#    → 「leader が遅すぎて壊せなかった」点を bound として正しく使う。
#  - ブートストラップで vmax, d の CI（点が少ないので不確かさを明示）。
#
#  入力: vcrit_points.csv  列: R, vcrit, kind   kind ∈ {collapse, censored}
#        （未指定なら下の DEFAULT = 現論文 Table 6 の値で実行）
#  使い方: python3 python_ws/analyze_vcrit_fit.py [vcrit_points.csv]
#  出力: フィット係数 + CI をコンソール、figures 用に plot_vcrit_fit.py を併用。
# ============================================================================
import os
import sys
import csv
import numpy as np
from scipy.optimize import least_squares

# 現論文 Table 6（measured R, vcrit）。collapse=実測, censored=下界(≥)
DEFAULT = [
    (3.6, 1.16, "collapse"),
    (5.5, 1.32, "collapse"),
    (7.4, 1.57, "collapse"),
    (11.2, 1.66, "censored"),
    (15.0, 1.68, "censored"),
    (18.7, 1.70, "censored"),
]


def load_points(path):
    if path and os.path.exists(path):
        pts = []
        with open(path) as f:
            for d in csv.DictReader(f):
                pts.append((float(d["R"]), float(d["vcrit"]), d["kind"].strip()))
        return pts
    return DEFAULT


def model(p, R):
    vmax, d = p
    return vmax / (1.0 + d / R)


def residuals(p, pts):
    res = []
    for R, vc, kind in pts:
        m = model(p, R)
        if kind == "collapse":
            res.append(m - vc)                       # 通常残差
        else:  # censored: model >= bound であるべき。下回るぶんだけ罰則
            res.append(min(0.0, m - vc))             # 片側 hinge
    return np.asarray(res)


def fit(pts, p0=(2.2, 3.3)):
    sol = least_squares(residuals, p0, args=(pts,), method="lm" if False else "trf",
                        bounds=([0.5, 0.1], [5.0, 20.0]))
    vmax, d = sol.x
    col = [(R, vc) for R, vc, k in pts if k == "collapse"]
    rms = float(np.sqrt(np.mean([(model((vmax, d), R) - vc) ** 2 for R, vc in col])))
    return float(vmax), float(d), rms


def bootstrap(pts, n=2000, sigma=0.03, seed=0):
    rng = np.random.default_rng(seed)
    col = [(R, vc) for R, vc, k in pts if k == "collapse"]
    cen = [(R, vc, k) for R, vc, k in pts if k == "censored"]
    vmaxs, ds = [], []
    for _ in range(n):
        # collapse 点を復元抽出 + 観測ノイズ、censored 点はそのまま bound として保持
        idx = rng.integers(0, len(col), len(col))
        bs = [(col[i][0], col[i][1] + rng.normal(0, sigma), "collapse") for i in idx] + \
             [(R, vc, "censored") for R, vc, _ in cen]
        try:
            vm, d, _ = fit(bs)
            vmaxs.append(vm); ds.append(d)
        except Exception:
            pass
    q = lambda a: (float(np.percentile(a, 2.5)), float(np.percentile(a, 97.5)))
    return q(vmaxs), q(ds), (float(np.median(vmaxs)), float(np.median(ds)))


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else None
    pts = load_points(path)
    ncol = sum(1 for *_, k in pts if k == "collapse")
    ncen = sum(1 for *_, k in pts if k == "censored")
    print(f"points: {ncol} collapse, {ncen} censored "
          f"({'DEFAULT=Table6' if not path else path})")

    vmax, d, rms = fit(pts)
    print(f"\n[censored fit] vmax = {vmax:.3f} m/s,  d = {d:.3f} m,  RMS(collapse) = {rms:.4f} m/s")

    # 打ち切り点が binding かどうか（fit が bound を満たすか）
    print("  censored check (model vs lower bound):")
    binding = False
    for R, vc, k in pts:
        if k == "censored":
            m = model((vmax, d), R)
            ok = "OK(≥)" if m >= vc - 1e-9 else "VIOLATED(<)"
            if m < vc - 1e-9:
                binding = True
            print(f"    R={R:5.1f}: model {m:.3f}  bound ≥{vc:.2f}  {ok}")
    print(f"  → 打ち切り点は {'binding（fit を拘束している）' if binding else 'non-binding（consistent だが fit を変えない）'}")

    (vlo, vhi), (dlo, dhi), (vmed, dmed) = bootstrap(pts)
    print(f"\n[bootstrap 95% CI]  vmax {vmed:.2f} [{vlo:.2f}, {vhi:.2f}],  d {dmed:.2f} [{dlo:.2f}, {dhi:.2f}]")
    print(f"  → collapse 点が {ncol} 点のみだと d は不確か。点を増やすと締まる。")


if __name__ == "__main__":
    main()
