#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
スピードスイープ解析（x軸＝実測の親機速度, R×ω）。pandas不使用。
入力: python_ws/speed_logs/speed<cm/s>_rep<R>/proposed_apf/{Leader,Follower1..3}.csv
出力: python_ws/img/speed_vs_rmse.png  +  speed_results.csv

x軸は指令値ではなく、各runの親機軌跡を円フィットして得た実速度 = R×ω。
（arc長/Δt はEKFジッタで~20%過大になるため使わない）
"""
import os, glob, re, csv
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

SWEEP_ROOT   = "python_ws/speed_logs"
OUT_PNG      = "python_ws/img/speed_vs_rmse.png"
OUT_CSV      = "speed_results.csv"
STABLE_START = 15.0
PAIRS = [("Follower1","Follower2",4.24),("Follower2","Follower3",3.0),("Follower3","Follower1",3.0)]

def load(p):
    d = np.genfromtxt(p, delimiter=",", names=True)
    return {k: np.atleast_1d(d[k]) for k in d.dtype.names}

def repair(t):
    t = t.astype(float).copy()
    for i in range(1, len(t)):
        if t[i] <= t[i-1]: t[i] = t[i-1]
    return t

def find_dir(base):
    if os.path.exists(os.path.join(base, "Follower1.csv")): return base
    h = glob.glob(os.path.join(base, "**", "Follower1.csv"), recursive=True)
    return os.path.dirname(h[0]) if h else None

def leader_speed(logdir):
    L = load(os.path.join(logdir, "Leader.csv"))
    n, e = L["north"], L["east"]; t = repair(L["time"]); t -= t[0]
    m = t > 10
    n2, e2, t2 = n[m], e[m], t[m]
    A = np.c_[e2, n2, np.ones_like(e2)]
    s = np.linalg.lstsq(A, -(e2**2 + n2**2), rcond=None)[0]
    cE, cN = -s[0]/2, -s[1]/2
    R = np.hypot(e2 - cE, n2 - cN).mean()
    ang = np.unwrap(np.arctan2(n2 - cN, e2 - cE))
    dur = t2[-1] - t2[0]
    omega = abs(ang[-1] - ang[0]) / dur if dur > 0 else 0.0
    return R * omega

def tracking_shape(logdir):
    F = {n: load(os.path.join(logdir, f"{n}.csv")) for n in ["Follower1","Follower2","Follower3"]}
    rel = repair(F["Follower1"]["time"]); rel -= rel[0]
    sm = rel >= STABLE_START
    errs = [np.hypot(F[n]["north"]-F[n]["target_n"], F[n]["east"]-F[n]["target_e"]) for n in F]
    track = float(np.mean(np.mean(errs, axis=0)[sm]))
    pd = {(a,b): np.hypot(F[a]["north"]-F[b]["north"], F[a]["east"]-F[b]["east"]) for a,b,_ in PAIRS}
    shape = float(np.sqrt(np.mean([np.mean((pd[(a,b)][sm]-ideal)**2) for a,b,ideal in PAIRS])))
    return track, shape

def main():
    rex = re.compile(r"speed([0-9]+)_rep([0-9]+)")
    byc = {}
    for r in sorted(glob.glob(os.path.join(SWEEP_ROOT, "speed*_rep*"))):
        m = rex.search(os.path.basename(r))
        if not m: continue
        cmd = int(m.group(1))
        d = find_dir(os.path.join(r, "proposed_apf"))
        if not d: continue
        v = leader_speed(d)
        tr, sh = tracking_shape(d)
        byc.setdefault(cmd, {"v": [], "track": [], "shape": []})
        byc[cmd]["v"].append(v); byc[cmd]["track"].append(tr); byc[cmd]["shape"].append(sh)
    if not byc:
        print(f"[error] {SWEEP_ROOT} に speed*_rep* がありません。"); return

    cmds = sorted(byc)
    vx   = [np.mean(byc[c]["v"])     for c in cmds]
    vex  = [np.std(byc[c]["v"])      for c in cmds]
    tm   = [np.mean(byc[c]["track"]) for c in cmds]
    ts   = [np.std(byc[c]["track"])  for c in cmds]
    shm  = [np.mean(byc[c]["shape"]) for c in cmds]
    shs  = [np.std(byc[c]["shape"])  for c in cmds]

    os.makedirs(os.path.dirname(OUT_PNG), exist_ok=True)
    with open(OUT_CSV, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["cmd_cmps","actual_speed_mps","rep","TrackingError","ShapeError"])
        for c in cmds:
            for i in range(len(byc[c]["v"])):
                w.writerow([c, f"{byc[c]['v'][i]:.3f}", i+1,
                            f"{byc[c]['track'][i]:.3f}", f"{byc[c]['shape'][i]:.3f}"])

    plt.figure(figsize=(8.5, 6))
    plt.errorbar(vx, tm, yerr=ts, xerr=vex, marker="o", ms=8, lw=2.4, color="tab:red",
                 capsize=4, label="Absolute Tracking RMSE (Lag)")
    plt.errorbar(vx, shm, yerr=shs, xerr=vex, marker="s", ms=8, lw=2.4, color="tab:blue",
                 capsize=4, label="Relative Shape RMSE (Formation)")
    plt.xlabel("Measured leader speed [m/s]", fontsize=12)
    plt.ylabel("Steady-State RMSE [m]  (t > 15 s)", fontsize=12)
    #plt.title("Effect of leader speed (gain 0.30, APF on, 3 reps each)", fontsize=13)
    plt.ylim(bottom=0)
    plt.grid(True, ls="--", alpha=0.6); plt.legend(fontsize=11)
    plt.tight_layout(); plt.savefig(OUT_PNG, dpi=150); plt.savefig(OUT_PNG.replace(".png", ".pdf"))

    print("\n" + "="*64)
    print(f"{'cmd[cm/s]':>9}{'actual[m/s]':>13}{'Track':>11}{'Shape':>11}{'reps':>6}")
    print("-"*64)
    for i, c in enumerate(cmds):
        print(f"{c:>9}{vx[i]:>10.2f}+-{vex[i]:.2f}{tm[i]:>8.2f}+-{ts[i]:.2f}{shm[i]:>7.2f}+-{shs[i]:.2f}{len(byc[c]['v']):>6}")
    print("="*64)
    print(f"OK 図: {OUT_PNG}   CSV: {OUT_CSV}")

if __name__ == "__main__":
    main()
