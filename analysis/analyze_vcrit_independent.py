#!/usr/bin/env python3
# ============================================================================
#  analyze_vcrit_independent.py  —  M4-(B) 閾値循環を断つ独立 collapse 基準
#
#  問題: 0.60 m の Shape RMSE 閾値が「同じデータの単一 rater 視覚ラベル」で較正
#        され、その閾値で同じデータを分類している（循環）。
#  対策: Shape RMSE / 機間距離を一切使わない物理基準で再分類し、視覚ラベルと
#        一致するか（Cohen's κ）を見る。一致すれば分類は閾値だけに依存しない。
#
#  独立基準（主）= outer-follower 角速度欠損:
#    軌道中心まわりの各 follower の平均角速度 ω_F と leader の ω_L を比べ、
#    deficit = max_k (ω_L - ω_Fk)/ω_L。maintained: 全 follower が同ペース(≈0)。
#    collapse: 外側 follower が lap され ω が落ちる(deficit 大)。
#  副基準 = F1 絶対追従誤差の steady 区間トレンド slope（発散=collapse）。
#
#  rv_logs 構造: rv_logs/R<cmdR>_S<cmdS>_rep<k>/proposed_apf/{Leader,Follower1-3}.csv
#  使い方: python3 python_ws/analyze_vcrit_independent.py python_ws/rv_logs
# ============================================================================
import os
import re
import sys
import csv
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from analyze_robustness import (  # noqa: E402
    load_csv, load_followers, leader_Rv, rel_time, repair_forward,
    shape_rmse, STEADY_T,
)

ROOT = sys.argv[1] if len(sys.argv) > 1 else "python_ws/rv_logs"
OUT = "python_ws/vcrit_independent.csv"
DEFICIT_TH = float(os.environ.get("DEFICIT_TH", "0.10"))   # 10% 角速度欠損=collapse（原理ベース既定）
SHAPE_TH = 0.60                                            # 既存 Shape 閾値（参照のみ）

# 視覚ラベル（plot_vcrit.py の 目視列）: (cmdR,cmdS) -> o(maintained)/x(collapsed)/d(marginal)
VISUAL = {
 (400,100):"o",(400,150):"x",(400,175):"x",(400,200):"x",
 (600,100):"o",(600,150):"x",(600,175):"x",(600,200):"x",
 (800,100):"o",(800,150):"o",(800,175):"x",(800,200):"x",
 (1200,100):"o",(1200,150):"o",(1200,175):"d",(1200,200):"d",
 (1600,100):"o",(1600,150):"o",(1600,175):"o",(1600,200):"d",
 (2000,100):"o",(2000,150):"o",(2000,175):"o",(2000,200):"o",
}

CELL_RE = re.compile(r"R(\d+)_S(\d+)_rep(\d+)")


def fit_center(n, e):
    A = np.c_[e, n, np.ones_like(e)]
    s = np.linalg.lstsq(A, -(e ** 2 + n ** 2), rcond=None)[0]
    return (-s[1] / 2.0, -s[0] / 2.0)


def omega_about(n, e, cN, cE, t):
    ang = np.unwrap(np.arctan2(n - cN, e - cE))
    dur = t[-1] - t[0]
    return abs(ang[-1] - ang[0]) / dur if dur > 0 else 0.0


def find_reps(root):
    reps = []
    for dp, _, fns in os.walk(root):
        if "Leader.csv" in fns and "Follower1.csv" in fns:
            reps.append(dp)
    return sorted(reps)


def parse_cell(path):
    m = CELL_RE.search(path)
    return (int(m.group(1)), int(m.group(2)), int(m.group(3))) if m else (None, None, None)


def analyze_rep(rd):
    L = load_csv(os.path.join(rd, "Leader.csv"))
    f = load_followers(rd)
    if L is None or f is None or "north" not in L.dtype.names:
        return None
    R, v = leader_Rv(rd)
    rt = rel_time(f)
    mask = rt >= STEADY_T
    if int(np.count_nonzero(mask)) < 10:
        return None
    tL = repair_forward(L["time"]); tL -= tL[0]
    mL = tL >= STEADY_T
    Ln = np.asarray(L["north"], float)[mL]; Le = np.asarray(L["east"], float)[mL]; tLs = tL[mL]
    if len(Ln) < 10:
        return None
    cN, cE = fit_center(Ln, Le)
    wL = omega_about(Ln, Le, cN, cE, tLs)
    if wL <= 1e-6:
        return None
    deficits = []
    for k in (1, 2, 3):
        n = np.asarray(f[k]["north"], float)[mask]
        e = np.asarray(f[k]["east"], float)[mask]
        deficits.append((wL - omega_about(n, e, cN, cE, rt[mask])) / wL)
    deficit = float(max(deficits))
    n1 = np.asarray(f[1]["north"], float)[mask]; e1 = np.asarray(f[1]["east"], float)[mask]
    tn1 = np.asarray(f[1]["target_n"], float)[mask]; te1 = np.asarray(f[1]["target_e"], float)[mask]
    err1 = np.hypot(n1 - tn1, e1 - te1); ts = rt[mask]
    slope = float(np.polyfit(ts - ts[0], err1, 1)[0])
    return dict(R=R, v=v, shape=float(shape_rmse(f, mask)), deficit=deficit, slope=slope)


def cohens_kappa(a, b):
    cats = sorted(set(a) | set(b)); idx = {c: i for i, c in enumerate(cats)}; n = len(a)
    if n == 0:
        return float("nan")
    m = np.zeros((len(cats), len(cats)))
    for x, y in zip(a, b):
        m[idx[x], idx[y]] += 1
    po = np.trace(m) / n
    pe = sum((m[i, :].sum() / n) * (m[:, i].sum() / n) for i in range(len(cats)))
    return (po - pe) / (1 - pe) if pe < 1 else 1.0


def main():
    reps = find_reps(ROOT)
    if not reps:
        print(f"[err] {ROOT} 以下に rep が見つかりません"); return
    per = []
    for rd in reps:
        r = analyze_rep(rd)
        if r is None:
            print(f"  [skip] {rd}"); continue
        cR, cS, rep = parse_cell(rd)
        r.update(cmdR=cR, cmdS=cS, rep=rep, rep_path=os.path.relpath(rd, ROOT))
        per.append(r)
    if not per:
        print("no usable reps."); return

    with open(OUT, "w", newline="") as fp:
        w = csv.DictWriter(fp, fieldnames=["rep_path", "cmdR", "cmdS", "rep", "R", "v", "shape", "deficit", "slope"])
        w.writeheader()
        for r in per:
            w.writerow({k: r[k] for k in ["rep_path", "cmdR", "cmdS", "rep", "R", "v", "shape", "deficit", "slope"]})

    # セル集計（cmdR,cmdS ごとに rep 平均）
    cells = {}
    for r in per:
        cells.setdefault((r["cmdR"], r["cmdS"]), []).append(r)
    print("=" * 112)
    print(f"  独立基準=角速度欠損(th {DEFICIT_TH:.2f})  | Shape は参照のみ(独立基準に未使用) | 視覚: o=maintain x=collapse d=marginal")
    print("-" * 112)
    auto_lab, shp_lab, vis_lab = [], [], []
    for (cR, cS) in sorted(cells, key=lambda c: (c[0], c[1])):
        rs = cells[(cR, cS)]
        Rm = np.mean([r["R"] for r in rs]); vm = np.mean([r["v"] for r in rs])
        shp = np.mean([r["shape"] for r in rs]); dfc = np.mean([r["deficit"] for r in rs])
        slp = np.mean([r["slope"] for r in rs])
        a = "collapse" if dfc > DEFICIT_TH else "maintain"
        s = "collapse" if shp > SHAPE_TH else "maintain"
        vis = VISUAL.get((cR, cS), "?")
        vbin = "collapse" if vis == "x" else "maintain"   # o,d -> maintain（閾値の意図に合わせ）
        auto_lab.append(a); shp_lab.append(s); vis_lab.append(vbin)
        mark = lambda x: "COLLAPSE" if x == "collapse" else "maintain"
        print(f"  R{cR}/S{cS}  R~{Rm:5.1f} v~{vm:.2f} | Shape {shp:.2f} | ω-def {dfc*100:5.1f}% slope {slp:+.3f} "
              f"| 独立:{mark(a):8} Shape@0.6:{mark(s):8} 視覚:{vis}")
    print("=" * 112)
    k_auto = cohens_kappa(auto_lab, vis_lab)
    k_shp = cohens_kappa(shp_lab, vis_lab)
    print(f"  Cohen's κ  独立基準(ω-deficit) vs 視覚 = {k_auto:.3f}")
    print(f"  Cohen's κ  Shape@0.6        vs 視覚 = {k_shp:.3f}   ← これは閾値較正由来(循環)なので高くて当然")
    print(f"  → 独立基準の κ も高ければ、collapse 分類は Shape 閾値だけに依存しない物理的実体がある。")
    print(f"[csv] {OUT}")


if __name__ == "__main__":
    main()
