#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Phase 3-1: アブレーションの最終図・表（mean±std を median+IQR に置換した版）。

旧 plot_ablation_final.py / 旧 Fig.3 の問題（下限0の最接近に mean±std を当て、誤差バーが
負距離を指す）を解消する。最接近のような下限0・歪んだ量は箱ひげ（median+IQR+min/max ひげ）で表し、
違反率は二項の Wilson 95%CI を併記する。

入力レイアウト（diag_variability.sh の出力）:
  python_ws/diag_logs/<cond>/rep<R>/{Leader,Follower1..3}.csv
  cond ∈ {baseline_a, proposed_noapf, proposed_apf}（存在するものだけ描く）

出力:
  python_ws/img/ablation_v2.{png,pdf}   … 左=Shape RMSE 箱ひげ, 右=最接近 箱ひげ＋閾値＋breach
  python_ws/ablation_v2_summary.csv      … median/IQR/range, mean±std(参考), breach n/K, Wilson CI

論文の既存定義に一致: 定常 t>=15s, repair_forward, 公称 (1,2)=4.24/(2,3)=3.0/(3,1)=3.0,
shape は式(17), min は行同期・補間なし。タイトルなし・英語ラベル・png/pdf 同時出力。
"""
import os, glob, math, argparse
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

STABLE_START = 15.0
COLLISION    = 1.0
PAIRS = [("Follower1", "Follower2", 4.24),
         ("Follower2", "Follower3", 3.0),
         ("Follower3", "Follower1", 3.0)]
COND_ORDER = ["baseline_a", "proposed_noapf", "proposed_apf"]
COND_LABEL = {"baseline_a": "Baseline A\n(Identical)",
              "proposed_noapf": "Proposed\n(w/o APF)",
              "proposed_apf": "Proposed\n(w/ APF)"}


def load(p):
    if not os.path.exists(p) or os.path.getsize(p) == 0:
        return None
    d = np.genfromtxt(p, delimiter=",", names=True)
    return {k: np.atleast_1d(d[k]).astype(float) for k in d.dtype.names}


def repair_forward(t):
    t = np.asarray(t, dtype=float).copy()
    for i in range(1, len(t)):
        if t[i] <= t[i - 1]:
            t[i] = t[i - 1]
    return t


def find_dir(base):
    if os.path.exists(os.path.join(base, "Follower1.csv")):
        return base
    h = glob.glob(os.path.join(base, "**", "Follower1.csv"), recursive=True)
    return os.path.dirname(h[0]) if h else None


def metrics(logdir):
    F = {n: load(os.path.join(logdir, f"{n}.csv")) for n in ["Follower1", "Follower2", "Follower3"]}
    if any(v is None for v in F.values()):
        return None
    rel = repair_forward(F["Follower1"]["time"]); rel -= rel[0]
    sm = rel >= STABLE_START
    if sm.sum() < 5:
        return None
    pd = {(a, b): np.hypot(F[a]["north"] - F[b]["north"], F[a]["east"] - F[b]["east"]) for a, b, _ in PAIRS}
    shape = float(np.sqrt(np.mean([np.mean((pd[(a, b)][sm] - ideal) ** 2) for a, b, ideal in PAIRS])))
    mind = np.min(np.vstack([pd[(a, b)] for a, b, _ in PAIRS]), axis=0)
    smin = float(mind[sm].min())
    return shape, smin


def wilson(k, n, z=1.96):
    if n == 0:
        return (float("nan"), float("nan"))
    p = k / n
    den = 1 + z * z / n
    c = (p + z * z / (2 * n)) / den
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return (max(0.0, c - h), min(1.0, c + h))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default="python_ws/diag_logs")
    ap.add_argument("--out", default="python_ws/img/ablation_v2.png")
    ap.add_argument("--csv", default="python_ws/ablation_v2_summary.csv")
    args = ap.parse_args()

    present, shp, smn, breach = [], {}, {}, {}
    for cond in COND_ORDER:
        reps = sorted(glob.glob(os.path.join(args.root, cond, "rep*")))
        s_list, m_list = [], []
        for rd in reps:
            d = find_dir(rd)
            if d is None:
                continue
            r = metrics(d)
            if r is None:
                continue
            s_list.append(r[0]); m_list.append(r[1])
        if m_list:
            present.append(cond)
            shp[cond] = np.array(s_list)
            smn[cond] = np.array(m_list)
            breach[cond] = int(np.sum(np.array(m_list) < COLLISION))

    if not present:
        print(f"[error] {args.root} に解析対象が見つかりません。")
        return

    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    fig, (axL, axR) = plt.subplots(1, 2, figsize=(12, 5.5))
    x = np.arange(len(present))
    labels = [COND_LABEL[c] for c in present]

    # 左: Shape RMSE 箱ひげ
    axL.boxplot([shp[c] for c in present], positions=x, widths=0.55,
                showmeans=True, whis=(0, 100),
                medianprops=dict(color="black", lw=2),
                meanprops=dict(marker="D", markerfacecolor="white", markeredgecolor="black", ms=6))
    for i, c in enumerate(present):
        axL.scatter(np.full_like(shp[c], x[i]) + np.random.uniform(-0.08, 0.08, len(shp[c])),
                    shp[c], s=18, color="tab:red", alpha=0.5, zorder=3)
    axL.set_ylabel("Steady-state Shape RMSE [m]", fontsize=12)
    axL.set_xticks(x); axL.set_xticklabels(labels, fontsize=10)
    axL.set_ylim(bottom=0); axL.grid(True, axis="y", ls="--", alpha=0.5)

    # 右: 最接近 箱ひげ＋閾値＋breach（Wilson CI）
    axR.boxplot([smn[c] for c in present], positions=x, widths=0.55,
                showmeans=True, whis=(0, 100),
                medianprops=dict(color="black", lw=2),
                meanprops=dict(marker="D", markerfacecolor="white", markeredgecolor="black", ms=6))
    for i, c in enumerate(present):
        axR.scatter(np.full_like(smn[c], x[i]) + np.random.uniform(-0.08, 0.08, len(smn[c])),
                    smn[c], s=18, color="tab:blue", alpha=0.5, zorder=3)
    axR.axhline(COLLISION, color="red", ls="--", lw=2, label=f"Collision threshold ({COLLISION:.1f} m)")
    axR.axhspan(0, COLLISION, color="red", alpha=0.07)
    ytop = axR.get_ylim()[1]
    for i, c in enumerate(present):
        n = len(smn[c]); lo, hi = wilson(breach[c], n)
        axR.text(x[i], ytop * 0.97, f"breach {breach[c]}/{n}\nWilson [{lo:.2f},{hi:.2f}]",
                 ha="center", va="top", fontsize=8.5, color="black")
    axR.set_ylabel("Steady-state closest approach [m]", fontsize=12)
    axR.set_xticks(x); axR.set_xticklabels(labels, fontsize=10)
    axR.set_ylim(bottom=0); axR.legend(fontsize=10, loc="lower right")
    axR.grid(True, axis="y", ls="--", alpha=0.5)

    plt.tight_layout()
    plt.savefig(args.out, dpi=150)
    plt.savefig(args.out.replace(".png", ".pdf"))
    plt.close(fig)

    # 集計CSV + コンソール
    def stats(v):
        return (np.median(v), np.percentile(v, 25), np.percentile(v, 75),
                v.min(), v.max(), v.mean(), v.std(ddof=1) if len(v) > 1 else 0.0)
    with open(args.csv, "w") as fp:
        fp.write("cond,N,shape_median,shape_mean,shape_std,"
                 "min_median,min_q25,min_q75,min_min,min_max,min_mean,min_std,"
                 "breach,wilson_lo,wilson_hi\n")
        print("\n" + "=" * 74)
        for c in present:
            n = len(smn[c]); lo, hi = wilson(breach[c], n)
            sh = stats(shp[c]); mn = stats(smn[c])
            print(f" {COND_LABEL[c].replace(chr(10),' '):<22} "
                  f"Shape med {sh[0]:.2f} (mean {sh[5]:.2f}±{sh[6]:.2f}) | "
                  f"min med {mn[0]:.2f} IQR[{mn[1]:.2f},{mn[2]:.2f}] | breach {breach[c]}/{n} W[{lo:.2f},{hi:.2f}]")
            fp.write(f"{c},{n},{sh[0]:.3f},{sh[5]:.3f},{sh[6]:.3f},"
                     f"{mn[0]:.3f},{mn[1]:.3f},{mn[2]:.3f},{mn[3]:.3f},{mn[4]:.3f},{mn[5]:.3f},{mn[6]:.3f},"
                     f"{breach[c]},{lo:.3f},{hi:.3f}\n")
        print("=" * 74)
    print(f"[fig] {args.out} (+.pdf)\n[csv] {args.csv}")


if __name__ == "__main__":
    main()
