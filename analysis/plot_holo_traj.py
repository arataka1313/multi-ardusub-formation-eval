#!/usr/bin/env python3
# ============================================================================
#  plot_holo_traj.py  —  形成過渡の代表軌道: 非ホロ(looping) vs ホロ(直進slide)
#   入力 : python_ws/holo_logs/<mode>/sp<SP>/rep*/  (Leader/Follower CSV)
#   出力 : python_ws/img/holo_repr_traj.{png,pdf}  (1x2: nonholo | holo)
#   選定 : 各モードで「形成過渡(0<t<15s)の最接近が中央値に最も近い rep」を自動選定
#          （cherry-pick を避ける）。横軸 East, 縦軸 North（paper Fig5/7 と同じ）。
#   表示 : forming 窓 0..TMAX 秒の F1/F2/F3 軌道 + leader(薄) + spawn(○)/終点(×)。
# ============================================================================
import os
import sys
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from analyze_robustness import load_followers, leader_Rv, rel_time, min_dist_series, load_csv  # noqa: E402

ROOT = "python_ws/holo_logs"
IMG = "python_ws/img"
SP = os.environ.get("HOLO_TRAJ_SP", "sp50")   # 形成過渡が最も見やすい低速を既定に
TMAX = float(os.environ.get("HOLO_TRAJ_TMAX", "25"))
FC = {1: "#d62728", 2: "#1f77b4", 3: "#2ca02c"}  # F1 red, F2 blue, F3 green


def pick_median_rep(mode):
    d = os.path.join(ROOT, mode, SP)
    recs = []
    for rep in sorted(os.listdir(d)):
        f = load_followers(os.path.join(d, rep))
        if f is None:
            continue
        rt = rel_time(f)
        tmask = (rt > 0) & (rt < 15)
        if int(np.count_nonzero(tmask)) < 3:
            continue
        recs.append((rep, float(min_dist_series(f)[tmask].min())))
    med = np.median([v for _, v in recs])
    rep = min(recs, key=lambda r: abs(r[1] - med))
    return os.path.join(d, rep[0]), rep[1]


def panel(ax, rep_dir, approach, title_label):
    f = load_followers(rep_dir)
    rt = rel_time(f)
    m = (rt >= 0) & (rt <= TMAX)
    for k in (1, 2, 3):
        e = np.asarray(f[k]["east"])[m]
        n = np.asarray(f[k]["north"])[m]
        ax.plot(e, n, color=FC[k], lw=1.6, label=f"Follower {k}")
        ax.plot(e[0], n[0], color=FC[k], marker="o", ms=8, mfc="white", mew=1.6)  # spawn
        ax.plot(e[-1], n[-1], color=FC[k], marker="x", ms=8, mew=2)               # end
    # leader（薄い黒）
    L = load_csv(os.path.join(rep_dir, "Leader.csv"))
    if L is not None and "north" in L.dtype.names:
        tL = np.asarray(L["time"], float)
        tL = tL - tL[0]
        mL = (tL >= 0) & (tL <= TMAX)
        ax.plot(np.asarray(L["east"])[mL], np.asarray(L["north"])[mL],
                color="0.4", lw=1.2, ls="-", alpha=0.7, label="Leader")
    ax.set_aspect("equal", adjustable="box")
    ax.set_xlabel("East [m]")
    ax.grid(True, ls=":", alpha=0.5)
    ax.text(0.03, 0.97, f"{title_label}\nforming closest approach: {approach:.2f} m",
            transform=ax.transAxes, va="top", ha="left", fontsize=10,
            bbox=dict(boxstyle="round", fc="white", ec="0.7", alpha=0.85))


def main():
    os.makedirs(IMG, exist_ok=True)
    nd, na = pick_median_rep("nonholo")
    hd, ha = pick_median_rep("holo")
    fig, (axL, axR) = plt.subplots(1, 2, figsize=(12, 5.6), sharex=True, sharey=True)
    panel(axL, nd, na, "Non-holonomic (mode 40)")
    panel(axR, hd, ha, "Holonomic (mode 46)")
    axL.set_ylabel("North [m]")
    axR.legend(fontsize=9, loc="lower right")
    fig.tight_layout()
    for ext in ("png", "pdf"):
        fig.savefig(os.path.join(IMG, f"holo_repr_traj.{ext}"), dpi=150, bbox_inches="tight")
    plt.close(fig)
    print(f"[fig] {os.path.join(IMG, 'holo_repr_traj')}.png (+.pdf)")
    print(f"  nonholo: {nd} (approach {na:.2f} m)")
    print(f"  holo:    {hd} (approach {ha:.2f} m)")


if __name__ == "__main__":
    main()
