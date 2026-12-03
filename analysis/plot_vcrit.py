#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
(R, v) 2次元スイープの解析（shape3 / 目視校正済み閾値 0.60 版）。
「隊形維持」判定: 定常 shape3 < 0.60 m。
  shape3 = 子機3機の相互距離の「公称ひし形(4.24/3.0/3.0 m)」からの RMS 偏差（固定理想）。
  ※ ablation/safety スクリプトと同一の shape3 定義（全パイプライン統一）。
  ※ 閾値0.60は24条件の目視ラベルを参照して校正した。
   維持側 ≤0.40 m，崩壊側 ≥0.63 m と重なりなく分離し，
   △は中間の遷移帯に位置した。
     （維持側 ≤0.40 m / 崩壊側 ≥0.63 m と分離、△は中間の遷移帯）で校正。

出力:
  python_ws/img/feasibility_map.png            … (実速度,実半径) 色=shape3 ＋ 目視ラベル(○/×/△)
  python_ws/img/vcrit_vs_radius.png            … v_crit(R) @0.60 ＋ 理論線 v_max/(1+d/R)
  python_ws/img/vcrit_threshold_sensitivity.png… 閾値0.5と0.60のv_crit(R)（トレンド頑健性）
  rv_results.csv                               … shape3, 維持@0.60, 目視ラベル付き
"""
import os, glob, re, csv
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

try:
    from scipy.optimize import minimize
except Exception:
    minimize = None

ROOT         = "python_ws/rv_logs"
IMG          = "python_ws/img"
OUT_CSV      = "rv_results.csv"
STABLE_START = 15.0
SHAPE_THRESH = 0.60
THRESH_SENS  = [0.5, 0.6, 0.7]
D_OUTER      = 2.12
PAIRS = [("Follower1","Follower2",4.24),("Follower2","Follower3",3.0),("Follower3","Follower1",3.0)]

# 24条件の目視グランドトゥルース  o=維持, x=崩壊, d=△(概ね維持/たまに外側機が遅れ崩れる)
VISUAL = {
 (400,100):'o',(400,150):'x',(400,175):'x',(400,200):'x',
 (600,100):'o',(600,150):'x',(600,175):'x',(600,200):'x',
 (800,100):'o',(800,150):'o',(800,175):'x',(800,200):'x',
 (1200,100):'o',(1200,150):'o',(1200,175):'d',(1200,200):'d',
 (1600,100):'o',(1600,150):'o',(1600,175):'o',(1600,200):'d',
 (2000,100):'o',(2000,150):'o',(2000,175):'o',(2000,200):'o',
}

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

def metrics(logdir):
    L = load(os.path.join(logdir, "Leader.csv"))
    n, e = L["north"], L["east"]; t = repair(L["time"]); t -= t[0]; m = t > 10
    n2, e2, t2 = n[m], e[m], t[m]
    A = np.c_[e2, n2, np.ones_like(e2)]
    s = np.linalg.lstsq(A, -(e2**2 + n2**2), rcond=None)[0]
    cE, cN = -s[0]/2, -s[1]/2
    R = float(np.hypot(e2-cE, n2-cN).mean())
    ang = np.unwrap(np.arctan2(n2-cN, e2-cE)); dur = t2[-1]-t2[0]
    v = R*abs(ang[-1]-ang[0])/dur if dur > 0 else 0.0
    F = {k: load(os.path.join(logdir, f"{k}.csv")) for k in ["Follower1","Follower2","Follower3"]}
    rel = repair(F["Follower1"]["time"]); rel -= rel[0]; sm = rel >= STABLE_START
    # shape3 = 子機相互距離の「公称ひし形(4.24/3.0/3.0)」からのズレRMS（固定理想）。
    # ablation/safety スクリプトと同一定義。目視ラベルに基づき閾値0.60で校正。
    pd = {(a,b): np.hypot(F[a]["north"]-F[b]["north"], F[a]["east"]-F[b]["east"]) for a,b,_ in PAIRS}
    shape = float(np.sqrt(np.mean([np.mean((pd[(a,b)][sm]-ideal)**2) for a,b,ideal in PAIRS])))
    return R, v, shape

def collect():
    rex = re.compile(r"R(\d+)_S(\d+)_rep(\d+)")
    cells = {}
    for d in sorted(glob.glob(os.path.join(ROOT, "R*_S*_rep*"))):
        mm = rex.search(os.path.basename(d))
        if not mm: continue
        cR, cS = int(mm.group(1)), int(mm.group(2))
        ld = find_dir(os.path.join(d, "proposed_apf"))
        if not ld: continue
        R, v, sh = metrics(ld)
        c = cells.setdefault((cR, cS), {"R": [], "v": [], "sh": []})
        c["R"].append(R); c["v"].append(v); c["sh"].append(sh)
    agg = {k: (np.mean(c["R"]), np.mean(c["v"]), np.mean(c["sh"])) for k, c in cells.items()}
    return cells, agg

def vcrit_at(cells, agg, thresh):
    rowsR = sorted(set(k[0] for k in cells))
    out = []
    for cR in rowsR:
        pts = sorted([(agg[(cR, cS)][1], agg[(cR, cS)][2], agg[(cR, cS)][0])
                      for cS in sorted(set(k[1] for k in cells if k[0] == cR))])
        vlist = [p[0] for p in pts]; shlist = [p[1] for p in pts]; Rm = float(np.mean([p[2] for p in pts]))
        vc = None
        for j in range(1, len(pts)):
            if shlist[j-1] < thresh <= shlist[j]:
                f = (thresh - shlist[j-1]) / (shlist[j] - shlist[j-1])
                vc = vlist[j-1] + f * (vlist[j] - vlist[j-1]); break
        if vc is None:
            cen = ">=" if all(x < thresh for x in shlist) else "<="
            vc = vlist[-1] if cen == ">=" else vlist[0]
        else:
            cen = ""
        out.append((Rm, vc, cen))
    return out

def model_vcrit(R, vmax, d):
    R = np.asarray(R, dtype=float)
    return vmax / (1.0 + d / R)

def _initial_fit_from_reciprocal(free):
    """Reciprocal-linear fit used only as an optimizer initial value."""
    Rn = np.array([p[0] for p in free], dtype=float)
    Vn = np.array([p[1] for p in free], dtype=float)
    b, a = np.polyfit(1.0 / Rn, 1.0 / Vn, 1)
    vmax, d = 1.0 / a, b / a
    if not np.isfinite(vmax) or vmax <= 0:
        vmax = float(np.max(Vn) * 1.2)
    if not np.isfinite(d) or d < 0:
        d = D_OUTER
    return np.array([vmax, d], dtype=float)

def fit_model(vcrit_pts, use_censored=True):
    """
    Fit vcrit(R)=vmax/(1+d/R).

    Exact/interpolated points contribute squared residuals.
    Right-censored no-breakdown cells (cen == ">=") are used as lower-bound
    inequality constraints, model(R) >= observed maximum speed.
    """
    free = [(Rm, vc) for Rm, vc, cen in vcrit_pts if cen == ""]
    lower = [(Rm, vc) for Rm, vc, cen in vcrit_pts if cen == ">="]
    if len(free) < 2:
        return None

    Rn = np.array([p[0] for p in free], dtype=float)
    Vn = np.array([p[1] for p in free], dtype=float)
    Rlb = np.array([p[0] for p in lower], dtype=float)
    Vlb = np.array([p[1] for p in lower], dtype=float)

    def sse(x):
        vmax, d = x
        pred = model_vcrit(Rn, vmax, d)
        return float(np.sum((pred - Vn) ** 2))

    x0 = _initial_fit_from_reciprocal(free)
    method = "reciprocal-init"

    if minimize is not None:
        constraints = []
        if use_censored:
            for Rm, lb in lower:
                constraints.append({
                    "type": "ineq",
                    "fun": lambda x, Rm=Rm, lb=lb: float(model_vcrit(Rm, x[0], x[1]) - lb)
                })
        res = minimize(
            sse, x0=x0,
            bounds=[(0.1, 10.0), (0.0, 100.0)],
            constraints=constraints,
            method="SLSQP",
            options={"ftol": 1e-12, "maxiter": 2000},
        )
        if res.success:
            x = res.x
            method = "censored-SLSQP" if use_censored else "exact-SLSQP"
        else:
            x = x0
            method = "fallback-reciprocal"
    else:
        x = x0
        method = "fallback-reciprocal-no-scipy"

    vmax, d = map(float, x)
    pred = model_vcrit(Rn, vmax, d)
    rms = float(np.sqrt(np.mean((Vn - pred) ** 2)))
    margins = model_vcrit(Rlb, vmax, d) - Vlb if len(lower) else np.array([])
    return {
        "vmax": vmax,
        "d": d,
        "rms": rms,
        "n_exact": len(free),
        "n_censored": len(lower),
        "margins": margins,
        "constraints_satisfied": bool(len(margins) == 0 or np.all(margins >= -1e-9)),
        "method": method,
    }

def main():
    os.makedirs(IMG, exist_ok=True)
    cells, agg = collect()
    if not cells:
        print(f"[error] {ROOT} に R*_S*_rep* がありません。"); return

    # CSV（目視ラベル付き）
    with open(OUT_CSV, "w", newline="") as f:
        w = csv.writer(f); w.writerow(["cmdR","cmdS","R_m","v_mps","shape3",f"maintained_{SHAPE_THRESH}","visual"])
        for (cR,cS),(R,v,sh) in sorted(agg.items()):
            w.writerow([cR,cS,f"{R:.2f}",f"{v:.2f}",f"{sh:.3f}",int(sh<SHAPE_THRESH),VISUAL.get((cR,cS),"")])

    vis_color = {'o':'#2e7d4f','x':'#c0392b','d':'#e08e0b'}
    vis_name  = {'o':'maintained (visual ○)','x':'collapsed (visual ×)','d':'marginal (visual △)'}

    # ── 図1: feasibility map（色=shape3, マーカー=目視ラベル）──
    vs  = np.array([a[1] for a in agg.values()])
    Rs  = np.array([a[0] for a in agg.values()])
    shs = np.array([a[2] for a in agg.values()])
    keys = list(agg.keys())
    fig, ax = plt.subplots(figsize=(8.6, 6.6))
    sc = ax.scatter(vs, Rs, c=shs, cmap="viridis", s=120, zorder=2,
                    vmin=0, vmax=max(1.0, shs.max()))
    cb = plt.colorbar(sc, ax=ax)
    cb.set_label("Steady Shape RMSE [m]", fontsize=11)
    for mk, lab in [('o','o'),('x','x'),('d','d')]:
        xs=[agg[k][1] for k in keys if VISUAL.get(k)==lab]
        ys=[agg[k][0] for k in keys if VISUAL.get(k)==lab]
        marker = {'o':'o','x':'X','d':'^'}[lab]
        ax.scatter(xs, ys, s=300, facecolor="none", edgecolor=vis_color[lab],
                   linewidth=2.2, marker=marker, zorder=3, label=vis_name[lab])
    ax.set_xlabel("Measured leader speed [m/s]", fontsize=12)
    ax.set_ylabel(r"Measured orbit radius $R$ [m]", fontsize=12)
    #ax.set_title("Feasibility map: shape3 (color) vs human visual label (marker)", fontsize=12.5)
    ax.grid(True, ls="--", alpha=0.5); ax.legend(fontsize=9.5, loc="lower center", bbox_to_anchor=(0.5, 1.01), ncol=3, frameon=False)
    plt.tight_layout(); plt.savefig(f"{IMG}/feasibility_map.png", dpi=150); plt.savefig(f"{IMG}/feasibility_map.pdf"); plt.close(fig)

    # ── 図2: v_crit(R) @0.60 ＋ 右打ち切り制約付きフィット ──
    vpts = vcrit_at(cells, agg, SHAPE_THRESH)
    fit = fit_model(vpts, use_censored=True)
    free = [(Rm, vc) for Rm, vc, cen in vpts if cen == ""]
    cens = [(Rm, vc) for Rm, vc, cen in vpts if cen == ">="]

    fig, ax = plt.subplots(figsize=(8, 6))

    if free:
        ax.scatter(
            [p[0] for p in free],
            [p[1] for p in free],
            s=140,
            color="tab:blue",
            zorder=4,
            label=r"Interpolated $v_{\mathrm{crit}}$"
        )

    if cens:
        ax.scatter(
            [p[0] for p in cens],
            [p[1] for p in cens],
            s=160,
            color="tab:orange",
            marker="^",
            zorder=4,
            label=r"Right-censored lower bound"
        )
        for Rm, vc in cens:
            ax.annotate(
                "", xy=(Rm, vc + 0.10), xytext=(Rm, vc),
                arrowprops=dict(arrowstyle="->", lw=1.4, color="black"),
                zorder=3
            )

    Rall = np.array([p[0] for p in vpts])
    Rfit = np.linspace(Rall.min() * 0.85, Rall.max() * 1.1, 100)

    if fit:
        vmax, d, rms, npt = fit["vmax"], fit["d"], fit["rms"], fit["n_exact"]
        ax.plot(
            Rfit,
            model_vcrit(Rfit, vmax, d),
            color="tab:orange",
            linestyle="-",
            lw=2.5,
            label=fr"Censored constrained fit ($v_{{\max}}$={vmax:.2f}, $d$={d:.2f}, RMS={rms:.3f})"
        )

    ax.set_xlabel(r"Measured orbit radius $R$ [m]", fontsize=12)
    ax.set_ylabel(r"Formation-maintainable leader speed $v_{\mathrm{crit}}$ [m/s]", fontsize=12)
    ax.grid(True, ls="--", alpha=0.6)
    ax.legend(fontsize=9.5)

    plt.tight_layout()
    plt.savefig(f"{IMG}/vcrit_vs_radius.png", dpi=150)
    plt.savefig(f"{IMG}/vcrit_vs_radius.pdf")
    plt.close(fig)

    # ── 図3: 閾値感度（0.5, 0.6, 0.7）──
    fig, ax = plt.subplots(figsize=(8, 6))
    cols = {0.5:"tab:gray", 0.6:"tab:blue", 0.7:"tab:red", 0.85:"tab:red"}
    for th in THRESH_SENS:
        vp = vcrit_at(cells, agg, th)
        fr = [(Rm,vc) for Rm,vc,cen in vp if cen==""]
        cn = [(Rm,vc) for Rm,vc,cen in vp if cen==">="]
        c = cols.get(th, "tab:blue")
        if fr:
            ax.scatter([p[0] for p in fr],[p[1] for p in fr], s=120, color=c, zorder=4,
                       label=f"threshold {th}: collapsed")
        if cn:
            ax.scatter([p[0] for p in cn],[p[1] for p in cn], s=130, color=c, marker="^",
                       facecolor="none", linewidth=2, zorder=4, label=f"threshold {th}: ≥ bound")
        ft = fit_model(vp, use_censored=True)
        if ft:
            vmax, d = ft["vmax"], ft["d"]
            Rf = np.linspace(min(p[0] for p in vp)*0.85, max(p[0] for p in vp)*1.1, 100)
            ax.plot(Rf, model_vcrit(Rf, vmax, d), "--", color=c, lw=1.8, alpha=0.8)
    ax.set_xlabel(r"Measured orbit radius $R$ [m]", fontsize=12)
    ax.set_ylabel(r"Formation-maintainable leader speed $v_{\mathrm{crit}}$ [m/s]", fontsize=12)
    #ax.set_title("v_crit(R) threshold sensitivity — trend is robust to threshold", fontsize=12)
    ax.grid(True, ls="--", alpha=0.6); ax.legend(fontsize=9.5)
    plt.tight_layout(); plt.savefig(f"{IMG}/vcrit_threshold_sensitivity.png", dpi=150); plt.savefig(f"{IMG}/vcrit_threshold_sensitivity.pdf"); plt.close(fig)

    # コンソール
    print("\n"+"="*78)
    print(f"{'cmdR':>5}{'R_m':>7}{'cmdS':>5}{'v':>6}{'shape3':>8}{'維持@'+str(SHAPE_THRESH):>10}{'目視':>6}")
    print("-"*78)
    for (cR,cS),(R,v,sh) in sorted(agg.items()):
        print(f"{cR:>5}{R:>7.2f}{cS:>5}{v:>6.2f}{sh:>8.2f}{('○' if sh<SHAPE_THRESH else '×'):>9}{VISUAL.get((cR,cS),''):>6}")
    print("="*78)
    print(f"v_crit(R) @ shape3<{SHAPE_THRESH}:")
    for Rm,vc,cen in vpts: print(f"  R={Rm:.1f} m -> {cen}{vc:.2f} m/s")
    if fit:
        print(f"censored fit: v_max={fit['vmax']:.2f} m/s, d={fit['d']:.2f} m (幾何d={D_OUTER}), exact点{fit['n_exact']}, censored点{fit['n_censored']}, RMS残差{fit['rms']:.3f}, method={fit['method']}")
        if fit['n_censored']:
            print("right-censored constraint margins [m/s]: " + ", ".join(f"{m:+.3f}" for m in fit['margins']))
            print(f"constraints satisfied: {fit['constraints_satisfied']}")
    print(f"✅ 図3枚 + {OUT_CSV}")

if __name__ == "__main__":
    main()
