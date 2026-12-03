#!/usr/bin/env python3
# ============================================================================
#  analyze_holo.py  —  Phase 2B 非ホロ vs ホロ 比較の集計
#   入力 : python_ws/holo_logs/<mode>/sp<speed>/rep<R>/  (Leader/Follower CSV)
#   出力 : python_ws/holo_summary.csv  +  コンソール表
#   指標 : analyze_robustness.py の関数を再利用（定義を完全一致させる）
#          - 実測速度 v (leader 円フィット),  Tracking RMSE (Eq16, 3機平均),
#            Shape RMSE (Eq17),  steady-state 最小機間距離（試行内 min）。
#   集計 : (mode, commanded speed) ごとに mean±std / 中央値・IQR / 違反率。
# ============================================================================
import os
import sys
import csv
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from analyze_robustness import (  # noqa: E402
    load_followers, leader_Rv, rel_time, shape_rmse,
    tracking_rmse_fresh, min_dist_series, STEADY_T, wilson,
)

ROOT = sys.argv[1] if len(sys.argv) > 1 else "python_ws/holo_logs"
OUT = sys.argv[2] if len(sys.argv) > 2 else "python_ws/holo_summary.csv"
COL = 1.0  # collision threshold [m]


def med_iqr(v):
    v = np.asarray(v, float)
    if v.size == 0:
        return float("nan"), float("nan"), float("nan")
    return float(np.median(v)), float(np.percentile(v, 25)), float(np.percentile(v, 75))


def analyze(root):
    rows = []
    if not os.path.isdir(root):
        print(f"[err] {root} がありません")
        return rows
    for mname in sorted(os.listdir(root)):
        mdir = os.path.join(root, mname)
        if not os.path.isdir(mdir):
            continue
        for spname in sorted(os.listdir(mdir)):
            spdir = os.path.join(mdir, spname)
            if not os.path.isdir(spdir) or not spname.startswith("sp"):
                continue
            vmeas, trk, shp, dmins = [], [], [], []
            tmins = []  # トランジェント(0<t<15s)の最接近（形成過渡の安全性）
            nviol, ntot = 0, 0
            for rep in sorted(os.listdir(spdir)):
                rd = os.path.join(spdir, rep)
                if not os.path.isdir(rd):
                    continue
                f = load_followers(rd)
                if f is None:
                    print(f"  [skip] {rd} (ログ不足)")
                    continue
                rt = rel_time(f)
                mask = rt >= STEADY_T
                if int(np.count_nonzero(mask)) < 5:
                    print(f"  [skip] {rd} (steady 区間不足)")
                    continue
                R, v = leader_Rv(rd)
                shp.append(shape_rmse(f, mask))
                trk.append(float(np.mean([tracking_rmse_fresh(f, k, mask) for k in (1, 2, 3)])))
                dser = min_dist_series(f)
                dmin = float(np.min(dser[mask]))
                dmins.append(dmin)
                tmask = (rt > 0) & (rt < STEADY_T)
                if int(np.count_nonzero(tmask)) > 3:
                    tmins.append(float(np.min(dser[tmask])))
                vmeas.append(v)
                ntot += 1
                if dmin < COL:
                    nviol += 1
            if ntot == 0:
                continue
            sp_cmd = int(spname.replace("sp", ""))
            dm_med, dm_q1, dm_q3 = med_iqr(dmins)
            tr_med, tr_q1, tr_q3 = med_iqr(tmins)
            lo, hi = wilson(nviol, ntot)
            rows.append(dict(
                mode=mname, sp_cmd=sp_cmd, n=ntot,
                v_meas=float(np.mean(vmeas)),
                trk_mean=float(np.mean(trk)), trk_std=float(np.std(trk)),
                shape_mean=float(np.mean(shp)), shape_std=float(np.std(shp)),
                dmin_med=dm_med, dmin_q1=dm_q1, dmin_q3=dm_q3,
                trans_med=tr_med, trans_q1=tr_q1, trans_q3=tr_q3,
                viol=f"{nviol}/{ntot}", wlo=lo, whi=hi,
            ))
    rows.sort(key=lambda r: (r["mode"], r["sp_cmd"]))
    return rows


def main():
    rows = analyze(ROOT)
    if not rows:
        print("no data."); return
    cols = ["mode", "sp_cmd", "n", "v_meas", "trk_mean", "trk_std",
            "shape_mean", "shape_std", "dmin_med", "dmin_q1", "dmin_q3",
            "trans_med", "trans_q1", "trans_q3",
            "viol", "wlo", "whi"]
    with open(OUT, "w", newline="") as fp:
        w = csv.DictWriter(fp, fieldnames=cols)
        w.writeheader()
        for r in rows:
            w.writerow({k: r[k] for k in cols})
    print("=" * 104)
    for r in rows:
        print(f"  {r['mode']:8} sp{r['sp_cmd']:<3} (n={r['n']}) | v~{r['v_meas']:.2f} "
              f"| Trk {r['trk_mean']:.2f}±{r['trk_std']:.2f} "
              f"| Shape {r['shape_mean']:.2f}±{r['shape_std']:.2f} "
              f"| steady min {r['dmin_med']:.2f} "
              f"| FORM min {r['trans_med']:.2f}[{r['trans_q1']:.2f},{r['trans_q3']:.2f}] "
              f"| breach {r['viol']}")
    print("=" * 104)
    print(f"[csv] {OUT}")


if __name__ == "__main__":
    main()
