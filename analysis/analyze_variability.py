#!/usr/bin/env python3
# ============================================================
# Phase 1-1 ばらつき診断の解析  (analyze_variability.py)
#   入力 : python_ws/diag_logs/<cond>/rep<R>/{Leader,Follower1-3,loop_timing,apf_events}.csv
#   出力 : python_ws/img/variability_band.{png,pdf}      ... 最接近距離の試行間アンサンブル幅
#          python_ws/img/loop_dt_hist.{png,pdf}          ... 制御ループ dt(送出間隔) の分布
#          python_ws/variability_summary.csv             ... 集計表
#   依存 : numpy, matplotlib のみ（pandas不使用）
#
#   定義は論文に一致:
#     - 定常区間 t>15s（各repのログ先頭時刻を 0 として相対化）
#     - 行同期・補間なしで機間距離を算出
#     - 公称ひし形 (1,2)=4.24, (2,3)=3.0, (3,1)=3.0  [F1=外側,F2=内側,F3=後方]
#     - Shape RMSE は式(17), steady-min は min_t d_min(t)
# ============================================================
import os, sys, glob, argparse, math
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

STEADY_T = 15.0
COL = 1.0                      # 衝突しきい値 [m]
NOM = {(1, 2): 4.24, (2, 3): 3.0, (3, 1): 3.0}
PAIRS = [(1, 2), (2, 3), (3, 1)]
COND_ORDER = ["baseline_a", "proposed_noapf", "proposed_apf"]
COND_LABEL = {"baseline_a": "Baseline A",
              "proposed_noapf": "Proposed (w/o APF)",
              "proposed_apf": "Proposed (w/ APF)"}


def load_csv(path):
    try:
        a = np.genfromtxt(path, delimiter=",", names=True)
        if a.size == 0:
            return None
        return np.atleast_1d(a)
    except Exception:
        return None


def repair_forward(t):
    """行順を保ったまま逆行点だけ前進クランプ（既存スクリプトと同一実装）。"""
    t = np.asarray(t, dtype=float).copy()
    for i in range(1, len(t)):
        if t[i] <= t[i - 1]:
            t[i] = t[i - 1]
    return t


def leader_Rv(rep_dir):
    """リーダー軌跡から実測 R, v を円フィットで推定（plot_vcrit/plot_speed_sweep と同一）。"""
    p = os.path.join(rep_dir, "Leader.csv")
    L = load_csv(p)
    if L is None or "north" not in L.dtype.names:
        return float("nan"), float("nan")
    n = np.asarray(L["north"], dtype=float)
    e = np.asarray(L["east"], dtype=float)
    t = repair_forward(L["time"]); t -= t[0]
    m = t > 10
    n2, e2, t2 = n[m], e[m], t[m]
    if len(n2) < 5:
        return float("nan"), float("nan")
    A = np.c_[e2, n2, np.ones_like(e2)]
    s = np.linalg.lstsq(A, -(e2 ** 2 + n2 ** 2), rcond=None)[0]
    cE, cN = -s[0] / 2, -s[1] / 2
    R = float(np.hypot(e2 - cE, n2 - cN).mean())
    ang = np.unwrap(np.arctan2(n2 - cN, e2 - cE))
    dur = t2[-1] - t2[0]
    v = R * abs(ang[-1] - ang[0]) / dur if dur > 0 else 0.0
    return R, float(v)


def rep_dirs(root, cond):
    ds = sorted(glob.glob(os.path.join(root, cond, "rep*")))
    return ds


def load_followers(rep_dir):
    f = {}
    for k in (1, 2, 3):
        a = load_csv(os.path.join(rep_dir, f"Follower{k}.csv"))
        if a is None:
            return None
        f[k] = a
    n = min(len(f[k]) for k in (1, 2, 3))
    if n < 5:
        return None
    for k in (1, 2, 3):
        f[k] = f[k][:n]
    return f


def rel_time(f):
    t = repair_forward(f[1]["time"])
    return t - t[0]


def inter_pair_dist(f, a, b):
    dn = f[a]["north"] - f[b]["north"]
    de = f[a]["east"] - f[b]["east"]
    return np.hypot(dn, de)


def min_dist_series(f):
    ds = np.vstack([inter_pair_dist(f, a, b) for (a, b) in PAIRS])
    return ds.min(axis=0)


def shape_rmse(f, mask):
    # 式(17): 各ペアで (d-dbar)^2 を時間平均 → ペア平均 → sqrt
    per_pair = []
    for (a, b) in PAIRS:
        d = inter_pair_dist(f, a, b)[mask]
        per_pair.append(np.mean((d - NOM[(a, b)]) ** 2))
    return math.sqrt(np.mean(per_pair))


def tracking_rmse(f, k, mask):
    dn = f[k]["north"][mask] - f[k]["target_n"][mask]
    de = f[k]["east"][mask] - f[k]["target_e"][mask]
    return math.sqrt(np.mean(dn ** 2 + de ** 2))


def wilson(k, n, z=1.96):
    if n == 0:
        return (float("nan"), float("nan"))
    p = k / n
    denom = 1 + z * z / n
    center = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return (max(0.0, center - half), min(1.0, center + half))


def summarize(vals):
    v = np.asarray(vals, dtype=float)
    return dict(n=len(v), median=np.median(v),
                q25=np.percentile(v, 25), q75=np.percentile(v, 75),
                vmin=v.min(), vmax=v.max(),
                mean=v.mean(), std=v.std(ddof=1) if len(v) > 1 else 0.0)


def analyze(root, outdir):
    os.makedirs(outdir, exist_ok=True)
    img = os.path.join(outdir, "img")
    os.makedirs(img, exist_ok=True)

    present = [c for c in COND_ORDER if rep_dirs(root, c)]
    if not present:
        print(f"[!] {root} に解析対象が見つかりません。")
        return

    summary_rows = []
    band = {}      # cond -> (grid, mean, q25, q75, vmin, vmax)
    dt_pool = {}   # cond -> list of dt

    for cond in present:
        steady_mins, shapes = [], []
        tr = {1: [], 2: [], 3: []}
        viol = 0
        curves = []   # (rel_t, min_dist) for band
        dts = []
        Rs, Vs = [], []
        apf_active_frac, apf_maxmag, apf_clamps = [], [], 0

        for rd in rep_dirs(root, cond):
            f = load_followers(rd)
            if f is None:
                print(f"  [skip] {rd} (ログ不足)")
                continue
            rt = rel_time(f)
            mask = rt >= STEADY_T
            if mask.sum() < 5:
                print(f"  [skip] {rd} (定常サンプル不足)")
                continue
            md = min_dist_series(f)
            smin = float(md[mask].min())
            steady_mins.append(smin)
            if smin < COL:
                viol += 1
            shapes.append(shape_rmse(f, mask))
            for k in (1, 2, 3):
                tr[k].append(tracking_rmse(f, k, mask))
            curves.append((rt, md))

            R_m, v_m = leader_Rv(rd)
            if np.isfinite(R_m):
                Rs.append(R_m); Vs.append(v_m)

            tlog = load_csv(os.path.join(rd, "loop_timing.csv"))
            if tlog is not None and "dt" in tlog.dtype.names:
                dd = np.asarray(tlog["dt"], dtype=float)
                dts.extend(dd[(dd > 0) & (dd < 5)].tolist())  # 起動直後の0や外れを除外

            alog = load_csv(os.path.join(rd, "apf_events.csv"))
            if alog is not None and "max_corr_mag" in alog.dtype.names:
                mm = np.asarray(alog["max_corr_mag"], dtype=float)
                ffa = np.asarray(alog["ff_active_directed"], dtype=float)
                cl = np.asarray(alog["n_clamped"], dtype=float)
                if mm.size:
                    apf_active_frac.append(float(np.mean((ffa > 0) |
                                            (np.asarray(alog["leader_active"], dtype=float) > 0))))
                    apf_maxmag.append(float(np.max(mm)))
                    apf_clamps += int(np.sum(cl))

        if not steady_mins:
            continue
        n = len(steady_mins)
        s = summarize(steady_mins)
        lo, hi = wilson(viol, n)
        sh = summarize(shapes)

        print("\n" + "=" * 64)
        print(f" {COND_LABEL[cond]}   (N={n} trials)")
        print("=" * 64)
        print(f"  steady min-dist [m]:  median {s['median']:.3f}  "
              f"IQR [{s['q25']:.3f}, {s['q75']:.3f}]  range [{s['vmin']:.3f}, {s['vmax']:.3f}]")
        print(f"                        (参考 mean±std: {s['mean']:.3f} ± {s['std']:.3f})")
        print(f"  threshold violations: {viol}/{n}   Wilson95% [{lo:.2f}, {hi:.2f}]")
        if Rs:
            print(f"  measured operating pt: R = {np.mean(Rs):.2f} ± {np.std(Rs):.2f} m   "
                  f"v = {np.mean(Vs):.2f} ± {np.std(Vs):.2f} m/s  (run-to-run spread of R,v)")
        print(f"  Shape RMSE [m]:       median {sh['median']:.3f}  "
              f"mean±std {sh['mean']:.3f} ± {sh['std']:.3f}")
        print(f"  per-follower Tracking RMSE [m] (mean over trials):")
        print(f"     F1 outer={np.mean(tr[1]):.2f}  F2 inner={np.mean(tr[2]):.2f}  "
              f"F3 rear={np.mean(tr[3]):.2f}")
        if dts:
            dd = np.asarray(dts)
            print(f"  loop dt [s]:          median {np.median(dd):.3f}  "
                  f"IQR [{np.percentile(dd,25):.3f}, {np.percentile(dd,75):.3f}]  "
                  f"p95 {np.percentile(dd,95):.3f}  (eff {1.0/np.median(dd):.1f} Hz)")
            dt_pool[cond] = dts
        if apf_maxmag:
            print(f"  APF activity:         active loops {np.mean(apf_active_frac)*100:.0f}%  "
                  f"max|Δ| median {np.median(apf_maxmag):.2f} m  clamps(total) {apf_clamps}")

        summary_rows.append([cond, n, s['median'], s['q25'], s['q75'], s['vmin'], s['vmax'],
                             s['mean'], s['std'], viol, lo, hi,
                             sh['median'], sh['mean'], sh['std'],
                             np.mean(tr[1]), np.mean(tr[2]), np.mean(tr[3])])

        # ── アンサンブル幅（定常 15s 以降を共通グリッドへ内挿） ──
        tmax = min(rt.max() for (rt, _) in curves)
        if tmax > STEADY_T + 2:
            grid = np.arange(STEADY_T, tmax, 0.5)
            M = np.vstack([np.interp(grid, rt, md) for (rt, md) in curves])
            band[cond] = (grid, M.mean(0), np.percentile(M, 25, 0),
                          np.percentile(M, 75, 0), M.min(0), M.max(0))

    # ── 図1: 最接近距離のアンサンブル幅 ──
    if band:
        plt.figure(figsize=(8, 4.5))
        colors = {"baseline_a": "#7f7f7f", "proposed_noapf": "#d62728",
                  "proposed_apf": "#1f77b4"}
        for cond in present:
            if cond not in band:
                continue
            g, mu, q25, q75, vmin, vmax = band[cond]
            c = colors.get(cond, None)
            plt.fill_between(g, vmin, vmax, color=c, alpha=0.12)
            plt.fill_between(g, q25, q75, color=c, alpha=0.30)
            plt.plot(g, mu, color=c, lw=2, label=COND_LABEL[cond])
        plt.axhline(COL, ls="--", color="r", lw=1, label=f"Collision threshold ({COL:.1f} m)")
        plt.xlabel("Steady-state time [s] (t > 15 s)")
        plt.ylabel("Min. inter-follower distance [m]")
        plt.legend(fontsize=8, loc="best")
        plt.grid(alpha=0.3)
        plt.tight_layout()
        for ext in ("png", "pdf"):
            plt.savefig(os.path.join(img, f"variability_band.{ext}"), dpi=150)
        plt.close()
        print(f"\n[fig] {img}/variability_band.png (+.pdf)")

    # ── 図2: ループ dt ヒストグラム ──
    if dt_pool:
        plt.figure(figsize=(7, 4))
        for cond, dts in dt_pool.items():
            plt.hist(dts, bins=60, alpha=0.5, label=f"{COND_LABEL[cond]} (med {np.median(dts):.3f}s)")
        plt.axvline(0.2, ls="--", color="k", lw=1, label="nominal 0.2 s")
        plt.xlabel("Control-loop dt = command send interval [s]")
        plt.ylabel("count")
        plt.legend(fontsize=8)
        plt.grid(alpha=0.3)
        plt.tight_layout()
        for ext in ("png", "pdf"):
            plt.savefig(os.path.join(img, f"loop_dt_hist.{ext}"), dpi=150)
        plt.close()
        print(f"[fig] {img}/loop_dt_hist.png (+.pdf)")

    # ── 集計CSV ──
    header = ("cond,N,min_median,min_q25,min_q75,min_min,min_max,min_mean,min_std,"
              "violations,wilson_lo,wilson_hi,shape_median,shape_mean,shape_std,"
              "trk_F1_outer,trk_F2_inner,trk_F3_rear")
    csv_path = os.path.join(outdir, "variability_summary.csv")
    with open(csv_path, "w") as fp:
        fp.write(header + "\n")
        for r in summary_rows:
            fp.write(",".join(f"{x:.4f}" if isinstance(x, float) else str(x) for x in r) + "\n")
    print(f"[csv] {csv_path}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default="python_ws/diag_logs")
    ap.add_argument("--out", default="python_ws")
    args = ap.parse_args()
    analyze(args.root, args.out)
