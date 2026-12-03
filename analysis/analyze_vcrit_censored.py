#!/usr/bin/env python3
import numpy as np
import pandas as pd
from pathlib import Path
from scipy.optimize import minimize
import matplotlib.pyplot as plt

OUTDIR = Path("python_ws/img")
OUTDIR.mkdir(parents=True, exist_ok=True)

# Table 6 values.
# status = "exact" means interpolated vcrit.
# status = "lower" means right-censored lower bound: vcrit >= value.
df = pd.DataFrame([
    {"R": 3.6,  "v": 1.16, "status": "exact"},
    {"R": 5.5,  "v": 1.32, "status": "exact"},
    {"R": 7.4,  "v": 1.57, "status": "exact"},
    {"R": 11.2, "v": 1.66, "status": "lower"},
    {"R": 15.0, "v": 1.68, "status": "lower"},
    {"R": 18.7, "v": 1.70, "status": "lower"},
])

# [ar_release] Optional input: vcrit_points.csv (R, vcrit, kind) from make_vcrit_points.py.
# Without an argument the hard-coded Table values above are used (original behaviour).
import sys as _sys
if len(_sys.argv) > 1:
    _p = pd.read_csv(_sys.argv[1])
    df = pd.DataFrame({
        "R": _p["R"].astype(float),
        "v": _p["vcrit"].astype(float),
        "status": _p["kind"].str.strip().map({"collapse": "exact", "censored": "lower"}),
    })
    print(f"[input] {_sys.argv[1]}")

def model(R, vmax, d):
    R = np.asarray(R, dtype=float)
    return vmax / (1.0 + d / R)

exact = df[df["status"] == "exact"].copy()
cens = df[df["status"] == "lower"].copy()

R_e = exact["R"].to_numpy()
v_e = exact["v"].to_numpy()
R_c = cens["R"].to_numpy()
v_lb = cens["v"].to_numpy()

def sse(params):
    vmax, d = params
    pred = model(R_e, vmax, d)
    return float(np.sum((pred - v_e) ** 2))

# Unconstrained fit to exact collapse/interpolated points only.
res_exact = minimize(
    sse,
    x0=np.array([2.2, 3.0]),
    bounds=[(0.1, 10.0), (0.0, 50.0)],
    method="Nelder-Mead",
    options={"maxiter": 10000, "xatol": 1e-12, "fatol": 1e-12},
)

# Censored constrained fit:
# exact points define the squared residuals,
# right-censored points impose model(R) >= lower bound.
constraints = []
for Rc, lb in zip(R_c, v_lb):
    constraints.append({
        "type": "ineq",
        "fun": lambda x, Rc=Rc, lb=lb: model(Rc, x[0], x[1]) - lb
    })

res_cens = minimize(
    sse,
    x0=res_exact.x,
    bounds=[(0.1, 10.0), (0.0, 50.0)],
    constraints=constraints,
    method="SLSQP",
    options={"ftol": 1e-12, "maxiter": 1000},
)

def summarize(name, res):
    vmax, d = res.x
    pred_e = model(R_e, vmax, d)
    pred_c = model(R_c, vmax, d)
    rmse = np.sqrt(np.mean((pred_e - v_e) ** 2))
    print("=" * 80)
    print(name)
    print(f"success: {res.success}")
    print(f"message: {res.message}")
    print(f"vmax = {vmax:.4f} m/s")
    print(f"d    = {d:.4f} m")
    print(f"RMSE on exact points = {rmse:.4f} m/s")
    print("\nExact points:")
    for R, obs, pred in zip(R_e, v_e, pred_e):
        print(f"  R={R:5.1f} | obs={obs:.3f} | pred={pred:.3f} | residual={pred-obs:+.3f}")
    print("\nRight-censored lower-bound points:")
    for R, lb, pred in zip(R_c, v_lb, pred_c):
        margin = pred - lb
        print(f"  R={R:5.1f} | lower={lb:.3f} | pred={pred:.3f} | constraint margin={margin:+.3f}")
    return vmax, d, rmse, pred_e, pred_c

vmax_e, d_e, rmse_e, _, _ = summarize("Exact-only fit", res_exact)
vmax_c, d_c, rmse_c, _, _ = summarize("Censored constrained fit", res_cens)

# Save numeric summary.
summary_rows = []
for label, res in [("exact_only", res_exact), ("censored_constrained", res_cens)]:
    vmax, d = res.x
    for _, row in df.iterrows():
        pred = model(row["R"], vmax, d)
        summary_rows.append({
            "fit": label,
            "R": row["R"],
            "status": row["status"],
            "observed_or_lower": row["v"],
            "predicted": pred,
            "margin_if_censored": pred - row["v"] if row["status"] == "lower" else np.nan,
        })

out_csv = Path("python_ws/vcrit_censored_fit_summary.csv")
pd.DataFrame(summary_rows).to_csv(out_csv, index=False)
print("=" * 80)
print(f"[csv] {out_csv}")

# Plot.
R_grid = np.linspace(2.5, 20.0, 300)
plt.figure(figsize=(6.2, 4.2))

plt.plot(
    R_grid, model(R_grid, vmax_e, d_e),
    "--", label=f"Exact-only fit ($v_{{max}}$={vmax_e:.2f}, $d$={d_e:.2f})"
)
plt.plot(
    R_grid, model(R_grid, vmax_c, d_c),
    "-", label=f"Censored fit ($v_{{max}}$={vmax_c:.2f}, $d$={d_c:.2f})"
)

plt.scatter(R_e, v_e, marker="o", s=60, label="Interpolated $v_{crit}$")
plt.scatter(R_c, v_lb, marker="^", s=70, label="Right-censored lower bound")

# Upward arrows for lower bounds.
for R, lb in zip(R_c, v_lb):
    plt.annotate(
        "", xy=(R, lb + 0.10), xytext=(R, lb),
        arrowprops=dict(arrowstyle="->", lw=1.2)
    )

plt.xlabel("Measured orbit radius $R$ [m]")
plt.ylabel("Formation-maintainable leader speed $v_{crit}$ [m/s]")
plt.grid(True, alpha=0.35)
plt.legend(fontsize=8)
plt.tight_layout()

out_png = OUTDIR / "vcrit_censored_fit.png"
out_pdf = OUTDIR / "vcrit_censored_fit.pdf"
plt.savefig(out_png, dpi=300)
plt.savefig(out_pdf)
print(f"[fig] {out_png}")
print(f"[fig] {out_pdf}")
