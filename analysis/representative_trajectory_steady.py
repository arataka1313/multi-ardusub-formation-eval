#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
代表repの「定常状態のみ(t>15s)」の軌跡図。収束螺旋を除いたオービットだけを表示する。
代表rep = APF定常最接近距離が全repの中央値に最も近いrep。
定常窓は ablation/safety と同一基準（Follower1先頭時刻 + STABLE_START）で全機を揃える。

■ 2つのモード（コマンドで切替）
  (A) アブレーション条件（既定）:
        python3 representative_trajectory_steady.py
      → python_ws/sweep_logs/gain0.30_rep*/proposed_apf/ から代表repを選ぶ（--gainで変更可）。
  (B) (R, v) スイープの任意セル:
        python3 representative_trajectory_steady.py --R 600 --S 100
      → python_ws/rv_logs/R600_S100_rep*/proposed_apf/ から代表repを選ぶ。
        R はコマンド半径[cm]、S はコマンド速度(×100, 例 100=1.0m/s)＝ログのフォルダ名に一致。

任意: --root で入力ルート, --out で出力先, --stable で定常開始[s] を上書きできる。
出力: 既定 python_ws/img/representative_trajectory_steady[_R<R>_S<S>].png
"""
import os, glob, argparse
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D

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

def steady_min(logdir, stable):
    F = {n: load(os.path.join(logdir, f"{n}.csv")) for n in ["Follower1","Follower2","Follower3"]}
    rel = repair(F["Follower1"]["time"]); rel -= rel[0]; sm = rel >= stable
    pd = [np.hypot(F[a]["north"]-F[b]["north"], F[a]["east"]-F[b]["east"]) for a,b,_ in PAIRS]
    return float(np.min(np.vstack(pd), axis=0)[sm].min())

def leader_Rv(logdir):
    """リーダー軌跡から実測の円半径Rと速度vを推定（図タイトル用）。"""
    L = load(os.path.join(logdir, "Leader.csv"))
    n, e = L["north"], L["east"]; t = repair(L["time"]); t -= t[0]; m = t > 10
    n2, e2, t2 = n[m], e[m], t[m]
    if len(n2) < 5: return None, None
    A = np.c_[e2, n2, np.ones_like(e2)]
    s = np.linalg.lstsq(A, -(e2**2 + n2**2), rcond=None)[0]
    cE, cN = -s[0]/2, -s[1]/2
    R = float(np.hypot(e2-cE, n2-cN).mean())
    ang = np.unwrap(np.arctan2(n2-cN, e2-cE)); dur = t2[-1]-t2[0]
    v = R*abs(ang[-1]-ang[0])/dur if dur > 0 else 0.0
    return R, v

def main():
    ap = argparse.ArgumentParser(description="定常オービット軌跡図（代表rep）")
    ap.add_argument("--R", type=int, default=None, help="(R,v)モード: コマンド半径[cm]（例 600）")
    ap.add_argument("--S", type=int, default=None, help="(R,v)モード: コマンド速度(×100, 例 100=1.0m/s)")
    ap.add_argument("--root", default=None, help="入力ルート（既定: rvモード=python_ws/rv_logs, ablationモード=python_ws/sweep_logs）")
    ap.add_argument("--out", default=None, help="出力PNGパス")
    ap.add_argument("--stable", type=float, default=15.0, help="定常開始時刻[s]（既定15）")
    ap.add_argument("--gain", default="0.30", help="ablationモードで代表を選ぶゲイン（既定: 0.30 = 論文のアブレーション）")
    args = ap.parse_args()

    rv_mode = args.R is not None and args.S is not None
    if (args.R is None) != (args.S is None):
        ap.error("--R と --S は両方指定してください（(R,v)モード）。")

    if rv_mode:
        root = args.root or "python_ws/rv_logs"
        pattern = os.path.join(root, f"R{args.R}_S{args.S}_rep*")
        tag = f"R{args.R}_S{args.S}"
        out = args.out or f"python_ws/img/representative_trajectory_steady_{tag}.png"
    else:
        root = args.root or "python_ws/sweep_logs"
        pattern = os.path.join(root, f"gain{args.gain}_rep*")
        tag = None
        out = args.out or "python_ws/img/representative_trajectory_steady.png"

    reps = sorted(glob.glob(pattern))
    if not reps:
        print(f"[error] 該当データがありません: {pattern}"); return

    vals = []
    for r in reps:
        d = find_dir(os.path.join(r, "proposed_apf"))
        if d: vals.append((r, steady_min(d, args.stable)))
    if not vals:
        print(f"[error] proposed_apf/ が見つかりません: {pattern}"); return
    med = np.median([v for _, v in vals])
    rep_dir, rep_val = min(vals, key=lambda kv: abs(kv[1]-med))
    rep_name = os.path.basename(rep_dir)

    apf = find_dir(os.path.join(rep_dir, "proposed_apf"))
    R_m, v_m = leader_Rv(apf)
    rv_txt = f"R≈{R_m:.1f} m, v≈{v_m:.2f} m/s" if R_m else (tag or rep_name)
    print(f"代表rep = {rep_name}  (APF定常最接近 {rep_val:.2f} m, 中央値 {med:.2f} m)  実測 {rv_txt}")

    L = load(os.path.join(apf, "Leader.csv"))
    F = {n: load(os.path.join(apf, f"{n}.csv")) for n in ["Follower1","Follower2","Follower3"]}
    f1t = repair(F["Follower1"]["time"]); steady_abs = f1t[0] + args.stable
    def mask_steady(D): return repair(D["time"]) >= steady_abs

    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    fig, ax = plt.subplots(figsize=(8, 8))
    for name, D, col, lw in [("Leader",L,"black",3.0),("Follower 1",F["Follower1"],"tab:red",1.6),
                             ("Follower 2",F["Follower2"],"tab:blue",1.6),("Follower 3",F["Follower3"],"tab:green",1.6)]:
        m = mask_steady(D); e, n = D["east"][m], D["north"][m]
        if len(e) == 0: continue
        ax.plot(e, n, color=col, lw=lw, alpha=0.9, label=name, zorder=3)
        ax.scatter(e[0],  n[0],  color=col, s=80,  marker="o", zorder=5, edgecolor="white", linewidth=0.9)
        ax.scatter(e[-1], n[-1], color=col, s=110, marker="X", zorder=5, edgecolor="white", linewidth=0.9)

    ax.set_xlabel("East [m]  (\u2192 E)", fontsize=12)
    ax.set_ylabel("North [m]  (\u2191 N)", fontsize=12)
    #ax.set_title(f"Steady-state orbits (t > {args.stable:.0f} s) \u2014 Proposed w/ APF  [{rv_txt}]", fontsize=12.5)
    ax.set_aspect("equal", adjustable="datalim"); ax.grid(True, ls="--", alpha=0.5)
    mh = [Line2D([0],[0], marker="o", color="gray", ls="", ms=9,  mec="white"),
          Line2D([0],[0], marker="X", color="gray", ls="", ms=10, mec="white")]
    h, l = ax.get_legend_handles_labels()
    ax.legend(h + mh, l + ["Start (t=%.0fs)"%args.stable, "End"], fontsize=10, loc="upper right")
    plt.tight_layout(); plt.savefig(out, dpi=150); plt.savefig(out.replace(".png", ".pdf"))
    print(f"OK 図: {out}")

if __name__ == "__main__":
    main()