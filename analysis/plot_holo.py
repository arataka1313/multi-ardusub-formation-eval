#!/usr/bin/env python3
# ============================================================================
#  plot_holo.py  —  Phase 2B 非ホロ vs ホロ 比較図
#   入力 : python_ws/holo_summary.csv  (analyze_holo.py)
#   出力 : python_ws/img/holo_compare.{png,pdf}  (1x3: Tracking | Shape | min-dist)
#   方針 : 図タイトルなし（説明は LaTeX caption）。横軸=実測 leader 速度。
#          非ホロ/ホロ を重ね描き。Tracking/Shape は mean±std、min-dist は中央値+IQR。
# ============================================================================
import os
import sys
import csv
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

SUM = sys.argv[1] if len(sys.argv) > 1 else "python_ws/holo_summary.csv"
IMG = sys.argv[2] if len(sys.argv) > 2 else "python_ws/img"
COL = 1.0
# mode 名 -> (label, color, marker, linestyle)
STYLE = {
    "nonholo": ("Non-holonomic (mode 40)", "#d62728", "s", "--"),
    "holo":    ("Holonomic (mode 46)", "#1f77b4", "o", "-"),
}


def load(path):
    rows = []
    with open(path) as f:
        for d in csv.DictReader(f):
            rows.append(d)
    return rows


def fnum(x):
    try:
        return float(x)
    except Exception:
        return float("nan")


def by_mode(rows):
    g = {}
    for r in rows:
        g.setdefault(r["mode"], []).append(r)
    for m in g:
        g[m].sort(key=lambda r: fnum(r["v_meas"]))
    return g


def main():
    rows = load(SUM)
    os.makedirs(IMG, exist_ok=True)
    g = by_mode(rows)

    fig, axs = plt.subplots(1, 3, figsize=(15, 4.6))
    axT, axS, axM = axs

    for mode, data in g.items():
        label, color, mk, ls = STYLE.get(mode, (mode, None, "o", "-"))
        x = [fnum(r["v_meas"]) for r in data]
        # Tracking RMSE (mean±std)
        axT.errorbar(x, [fnum(r["trk_mean"]) for r in data],
                     yerr=[fnum(r["trk_std"]) for r in data],
                     color=color, marker=mk, ls=ls, capsize=3, label=label)
        # Shape RMSE (mean±std)
        axS.errorbar(x, [fnum(r["shape_mean"]) for r in data],
                     yerr=[fnum(r["shape_std"]) for r in data],
                     color=color, marker=mk, ls=ls, capsize=3, label=label)
        # min inter-follower distance (median + IQR)
        mm = [fnum(r["dmin_med"]) for r in data]
        lo = [fnum(r["dmin_med"]) - fnum(r["dmin_q1"]) for r in data]
        hi = [fnum(r["dmin_q3"]) - fnum(r["dmin_med"]) for r in data]
        axM.errorbar(x, mm, yerr=[lo, hi],
                     color=color, marker=mk, ls=ls, capsize=3, label=label)

    axT.set_xlabel("Measured leader speed [m/s]")
    axT.set_ylabel("Tracking RMSE [m]")
    axT.grid(True, ls=":", alpha=0.5)
    axT.legend(fontsize=9)

    axS.set_xlabel("Measured leader speed [m/s]")
    axS.set_ylabel("Shape RMSE [m]")
    axS.grid(True, ls=":", alpha=0.5)

    axM.axhline(COL, color="red", ls="--", lw=1.5, label="Collision threshold (1.0 m)")
    axM.set_xlabel("Measured leader speed [m/s]")
    axM.set_ylabel("Steady min inter-follower distance [m]")
    axM.grid(True, ls=":", alpha=0.5)
    axM.legend(fontsize=9)

    fig.tight_layout()
    for ext in ("png", "pdf"):
        fig.savefig(os.path.join(IMG, f"holo_compare.{ext}"), dpi=150, bbox_inches="tight")
    plt.close(fig)
    print(f"[fig] {os.path.join(IMG, 'holo_compare')}.png (+.pdf)")

    # --- 形成過渡(0<t<15s)の最接近: holonomy の利点が出る図 ---
    fig2, ax = plt.subplots(figsize=(6.2, 4.6))
    for mode, data in g.items():
        label, color, mk, ls = STYLE.get(mode, (mode, None, "o", "-"))
        x = [fnum(r["v_meas"]) for r in data]
        mm = [fnum(r["trans_med"]) for r in data]
        lo = [fnum(r["trans_med"]) - fnum(r["trans_q1"]) for r in data]
        hi = [fnum(r["trans_q3"]) - fnum(r["trans_med"]) for r in data]
        ax.errorbar(x, mm, yerr=[lo, hi], color=color, marker=mk, ls=ls, capsize=3, label=label)
    ax.axhline(COL, color="red", ls="--", lw=1.5, label="Collision threshold (1.0 m)")
    ax.set_xlabel("Measured leader speed [m/s]")
    ax.set_ylabel("Formation-forming closest approach [m]")
    ax.grid(True, ls=":", alpha=0.5)
    ax.legend(fontsize=9)
    fig2.tight_layout()
    for ext in ("png", "pdf"):
        fig2.savefig(os.path.join(IMG, f"holo_transient.{ext}"), dpi=150, bbox_inches="tight")
    plt.close(fig2)
    print(f"[fig] {os.path.join(IMG, 'holo_transient')}.png (+.pdf)")


if __name__ == "__main__":
    main()
