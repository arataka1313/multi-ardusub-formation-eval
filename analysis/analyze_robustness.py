#!/usr/bin/env python3
# ============================================================
# Phase 2A ロバスト性解析 (analyze_robustness.py)
#   入力 : python_ws/robust_logs/<cond>/<cell>/rep<R>/{Leader,Follower1-3,
#                                                       apf_events,loop_timing,
#                                                       sent_targets,noisy_state,
#                                                       run_metadata.json}.csv
#   出力 : python_ws/robust_summary.csv   ... (cond,cell) ごと1行の集計表
#   依存 : numpy のみ（pandas不使用）
#
#   規約は Phase 1 / 論文に一致:
#     - 定常区間 t>15s（各repのフォロワ先頭時刻を0に相対化）
#     - 行同期・補間なしで機間距離、公称ひし形 (1,2)=4.24,(2,3)=(3,1)=3.0
#     - Shape RMSE は式(17), steady-min は min_t d_min(t), 衝突しきい値 1.0m
#   ロバスト性固有:
#     - sent_targets.csv が有れば actually-sent を、無ければ fresh(FollowerN target)を
#       sent とみなす fallback（clean/noise-only 用）。realized_delay=0, dropped=0 補完。
#     - Tracking RMSE は fresh基準 と sent基準 の2系統を算出。
#     - APF活性: active率, pre/post-clamp norm(中央値), clamp総数。
#     - 実効レイテンシ: sent_targets.realized_delay_s の定常中央値。dropout率も。
# ============================================================
import os, sys, glob, json, math
import numpy as np

STEADY_T = 15.0
COL = 1.0
NOM = {(1, 2): 4.24, (2, 3): 3.0, (3, 1): 3.0}
PAIRS = [(1, 2), (2, 3), (3, 1)]
ROOT = sys.argv[1] if len(sys.argv) > 1 else "python_ws/robust_logs"
OUT = sys.argv[2] if len(sys.argv) > 2 else "python_ws/robust_summary.csv"


def load_csv(path):
    try:
        if not os.path.exists(path) or os.path.getsize(path) == 0:
            return None
        a = np.genfromtxt(path, delimiter=",", names=True)
        if a.size == 0:
            return None
        return np.atleast_1d(a)
    except Exception:
        return None


def repair_forward(t):
    t = np.asarray(t, dtype=float).copy()
    for i in range(1, len(t)):
        if t[i] <= t[i - 1]:
            t[i] = t[i - 1]
    return t


def leader_Rv(rep_dir):
    L = load_csv(os.path.join(rep_dir, "Leader.csv"))
    if L is None or "north" not in L.dtype.names:
        return float("nan"), float("nan")
    n = np.asarray(L["north"], dtype=float); e = np.asarray(L["east"], dtype=float)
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
    return np.hypot(f[a]["north"] - f[b]["north"], f[a]["east"] - f[b]["east"])


def min_dist_series(f):
    return np.vstack([inter_pair_dist(f, a, b) for (a, b) in PAIRS]).min(axis=0)


def shape_rmse(f, mask):
    per_pair = []
    for (a, b) in PAIRS:
        d = inter_pair_dist(f, a, b)[mask]
        per_pair.append(np.mean((d - NOM[(a, b)]) ** 2))
    return math.sqrt(np.mean(per_pair))


def tracking_rmse_fresh(f, k, mask):
    """fresh planner target 基準（FollowerN.csv の target_n/target_e）。"""
    dn = f[k]["north"][mask] - f[k]["target_n"][mask]
    de = f[k]["east"][mask] - f[k]["target_e"][mask]
    return math.sqrt(np.mean(dn ** 2 + de ** 2))


def sent_maps(rep_dir):
    """sent_targets.csv -> {k: {round(time,6):(sent_n,sent_e)}}。無ければ None。"""
    a = load_csv(os.path.join(rep_dir, "sent_targets.csv"))
    if a is None or "sent_n" not in a.dtype.names:
        return None, None, None
    idx = np.asarray(a["idx"], dtype=int)
    t = np.asarray(a["time"], dtype=float)
    sn = np.asarray(a["sent_n"], dtype=float); se = np.asarray(a["sent_e"], dtype=float)
    realized = np.asarray(a["realized_delay_s"], dtype=float) if "realized_delay_s" in a.dtype.names else np.zeros_like(t)
    dropped = np.asarray(a["dropped"], dtype=float) if "dropped" in a.dtype.names else np.zeros_like(t)
    smap = {1: {}, 2: {}, 3: {}}
    for k in (1, 2, 3):
        m = idx == k
        for tt, x, y in zip(t[m], sn[m], se[m]):
            smap[k][round(tt, 6)] = (x, y)
    return smap, realized, dropped


def tracking_rmse_sent(f, k, mask, smap):
    """sent (実送信) target 基準。smap が無ければ fresh と同じ値を返す（fallback）。"""
    if smap is None:
        return tracking_rmse_fresh(f, k, mask)
    tt = repair_forward(f[k]["time"])
    sq = []
    mk = smap[k]
    fn = f[k]["north"]; fe = f[k]["east"]
    for i in np.where(mask)[0]:
        key = round(float(f[k]["time"][i]), 6)
        if key in mk:
            sx, sy = mk[key]
            sq.append((fn[i] - sx) ** 2 + (fe[i] - sy) ** 2)
    if not sq:
        return tracking_rmse_fresh(f, k, mask)
    return math.sqrt(np.mean(sq))


def wilson(k, n, z=1.96):
    if n == 0:
        return (float("nan"), float("nan"))
    p = k / n
    denom = 1 + z * z / n
    center = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return (max(0.0, center - half), min(1.0, center + half))


def med(v):
    v = np.asarray(v, dtype=float)
    return float(np.median(v)) if len(v) else float("nan")


def read_meta(rep_dir):
    p = os.path.join(rep_dir, "run_metadata.json")
    if os.path.exists(p):
        try:
            return json.load(open(p))
        except Exception:
            return {}
    return {}


def apf_activity(rep_dir):
    a = load_csv(os.path.join(rep_dir, "apf_events.csv"))
    if a is None or "max_corr_mag" not in a.dtype.names:
        return None
    mm = np.asarray(a["max_corr_mag"], dtype=float)
    post = np.asarray(a["max_corr_post"], dtype=float) if "max_corr_post" in a.dtype.names else mm
    ncl = np.asarray(a["n_clamped"], dtype=float) if "n_clamped" in a.dtype.names else np.zeros_like(mm)
    ffa = np.asarray(a["ff_active_directed"], dtype=float) if "ff_active_directed" in a.dtype.names else np.zeros_like(mm)
    la = np.asarray(a["leader_active"], dtype=float) if "leader_active" in a.dtype.names else np.zeros_like(mm)
    active = (ffa > 0) | (la > 0) | (mm > 0)
    return dict(active_frac=float(active.mean()),
                pre_med=float(np.median(mm[mm > 0])) if (mm > 0).any() else 0.0,
                post_med=float(np.median(post[post > 0])) if (post > 0).any() else 0.0,
                clamps=int(ncl.sum()))


def discover(root):
    out = []
    for cond in sorted(os.listdir(root)):
        cdir = os.path.join(root, cond)
        if not os.path.isdir(cdir):
            continue
        for cell in sorted(os.listdir(cdir)):
            celldir = os.path.join(cdir, cell)
            reps = sorted(glob.glob(os.path.join(celldir, "rep*")))
            if reps:
                out.append((cond, cell, reps))
    return out


HEADER = ["cond", "cell", "N",
          "NOISE_POS_STD", "NOISE_VEL_STD", "LATENCY_MS", "DROPOUT_P",
          "realized_lat_med_s", "dropout_frac",
          "min_median", "min_q25", "min_q75", "min_min", "min_max",
          "breach", "wilson_lo", "wilson_hi",
          "shape_median", "shape_mean", "shape_std",
          "trk_fresh_mean", "trk_fresh_std", "trk_sent_mean", "trk_sent_std",
          "R_mean", "R_std", "v_mean", "v_std",
          "apf_active_frac", "apf_pre_med", "apf_post_med", "apf_clamps_total"]


def analyze(root, outpath):
    cells = discover(root)
    if not cells:
        print(f"[!] {root} に解析対象が見つかりません。"); return
    rows = []
    for cond, cell, reps in cells:
        mins, shapes, viol = [], [], 0
        trf, trs = [], []
        Rs, Vs = [], []
        lat_meds, drop_fracs = [], []
        af_frac, af_pre, af_post, af_cl = [], [], [], 0
        meta0 = {}
        used = 0
        for rd in reps:
            f = load_followers(rd)
            if f is None:
                print(f"  [skip] {rd} (ログ不足)"); continue
            rt = rel_time(f); mask = rt >= STEADY_T
            if mask.sum() < 5:
                print(f"  [skip] {rd} (定常不足)"); continue
            if not meta0:
                meta0 = read_meta(rd)
            used += 1
            md = min_dist_series(f); smin = float(md[mask].min())
            mins.append(smin)
            if smin < COL:
                viol += 1
            shapes.append(shape_rmse(f, mask))
            smap, realized, dropped = sent_maps(rd)
            trf.append(np.mean([tracking_rmse_fresh(f, k, mask) for k in (1, 2, 3)]))
            trs.append(np.mean([tracking_rmse_sent(f, k, mask, smap) for k in (1, 2, 3)]))
            if realized is not None and len(realized):
                lat_meds.append(float(np.median(realized)))
                drop_fracs.append(float(np.mean(dropped)))
            else:
                lat_meds.append(0.0); drop_fracs.append(0.0)
            R_m, v_m = leader_Rv(rd)
            if np.isfinite(R_m):
                Rs.append(R_m); Vs.append(v_m)
            af = apf_activity(rd)
            if af:
                af_frac.append(af["active_frac"]); af_pre.append(af["pre_med"])
                af_post.append(af["post_med"]); af_cl += af["clamps"]
        if used == 0:
            continue
        n = used
        wlo, whi = wilson(viol, n)
        def ms(x): 
            x = np.asarray(x, float)
            return (float(x.mean()), float(x.std(ddof=1) if len(x) > 1 else 0.0)) if len(x) else (float("nan"), float("nan"))
        sh_m, sh_s = ms(shapes); tf_m, tf_s = ms(trf); ts_m, ts_s = ms(trs)
        R_m, R_s = ms(Rs); v_m, v_s = ms(Vs)
        mq = np.percentile(mins, [25, 75]) if mins else [float("nan")] * 2
        rows.append([
            cond, cell, n,
            meta0.get("NOISE_POS_STD", ""), meta0.get("NOISE_VEL_STD", ""),
            meta0.get("LATENCY_MS", ""), meta0.get("DROPOUT_P", ""),
            round(med(lat_meds), 4), round(med(drop_fracs), 4),
            round(med(mins), 4), round(mq[0], 4), round(mq[1], 4),
            round(min(mins), 4), round(max(mins), 4),
            f"{viol}/{n}", round(wlo, 3), round(whi, 3),
            round(med(shapes), 4), round(sh_m, 4), round(sh_s, 4),
            round(tf_m, 4), round(tf_s, 4), round(ts_m, 4), round(ts_s, 4),
            round(R_m, 3), round(R_s, 3), round(v_m, 3), round(v_s, 3),
            round(med(af_frac), 3) if af_frac else "",
            round(med(af_pre), 3) if af_pre else "",
            round(med(af_post), 3) if af_post else "",
            af_cl if af_frac else "",
        ])

    os.makedirs(os.path.dirname(outpath) or ".", exist_ok=True)
    with open(outpath, "w") as fo:
        fo.write(",".join(HEADER) + "\n")
        for r in rows:
            fo.write(",".join(str(x) for x in r) + "\n")

    # 画面サマリ
    print("=" * 100)
    for r in rows:
        d = dict(zip(HEADER, r))
        print(f" {d['cond']:>15} [{d['cell']:>9}] "
              f"N{d['NOISE_POS_STD']} L{d['LATENCY_MS']} D{d['DROPOUT_P']} "
              f"| min med {d['min_median']:>6} IQR[{d['min_q25']},{d['min_q75']}] "
              f"| breach {d['breach']:>5} W[{d['wilson_lo']},{d['wilson_hi']}] "
              f"| shape {d['shape_median']:>5} "
              f"| trk fresh {d['trk_fresh_mean']:>5}/sent {d['trk_sent_mean']:>5} "
              f"| R{d['R_mean']}/v{d['v_mean']} "
              f"| lat~{d['realized_lat_med_s']}s drop {d['dropout_frac']}")
    print("=" * 100)
    print(f"[csv] {outpath}")


if __name__ == "__main__":
    analyze(ROOT, OUT)
