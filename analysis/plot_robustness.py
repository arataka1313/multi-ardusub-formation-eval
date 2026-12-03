#!/usr/bin/env python3
# ============================================================
# Phase 2A ロバスト性プロット (plot_robustness.py)
#   入力 : python_ws/robust_summary.csv  (analyze_robustness.py の出力)
#   出力 : python_ws/img/robust_<axis>.{png,pdf}
#            axis = noise / latency / dropout （存在する掃引のみ）
#          python_ws/img/robust_cells.{png,pdf}  （任意セルの条件別比較; pilot用）
#   方針 : 図タイトルは付けない（説明は LaTeX caption 側）。APF on/off を重ね描き。
#   依存 : numpy, matplotlib のみ。
# ============================================================
import os, sys, csv, math
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

SUM = sys.argv[1] if len(sys.argv) > 1 else "python_ws/robust_summary.csv"
IMG = sys.argv[2] if len(sys.argv) > 2 else "python_ws/img"
COL = 1.0
CL = {"proposed_apf": ("Proposed (w/ APF)", "#1f77b4", "o", "-"),
      "proposed_noapf": ("Proposed (w/o APF)", "#d62728", "s", "--")}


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


def parse_breach(s):
    a, b = s.split("/"); return int(a), int(b)


def sweep_rows(rows, axis):
    """axis='noise'|'latency'|'dropout': その軸だけ変化（他2軸=0）するセルを抽出。
       戻り: {cond: [(xval, row), ...] xでソート}"""
    key = {"noise": "NOISE_POS_STD", "latency": "LATENCY_MS", "dropout": "DROPOUT_P"}[axis]
    others = {"noise": ["LATENCY_MS", "DROPOUT_P"],
              "latency": ["NOISE_POS_STD", "DROPOUT_P"],
              "dropout": ["NOISE_POS_STD", "LATENCY_MS"]}[axis]
    out = {}
    for r in rows:
        if any(fnum(r[o]) not in (0.0,) for o in others):
            continue
        out.setdefault(r["cond"], []).append((fnum(r[key]), r))
    for c in out:
        out[c].sort(key=lambda z: z[0])
    # x が2点以上ある条件が1つでもあれば掃引として採用
    if any(len({x for x, _ in v}) >= 2 for v in out.values()):
        return out
    return None


def two_panel(groups, xlabel, xs_are_numeric, outstem):
    """groups: {cond: [(x,row),...]}. 左=violation rate(+Wilson), 右=min-dist median(+IQR)。"""
    fig, (axL, axR) = plt.subplots(1, 2, figsize=(11, 4.3))
    for cond, (label, color, mk, ls) in CL.items():
        if cond not in groups:
            continue
        data = groups[cond]
        xs = [d[0] for d in data]
        xpos = xs if xs_are_numeric else list(range(len(xs)))
        # violation rate + Wilson
        vr, vlo, vhi = [], [], []
        for _, r in data:
            k, n = parse_breach(r["breach"]); vr.append(k / n)
            vlo.append(k / n - fnum(r["wilson_lo"])); vhi.append(fnum(r["wilson_hi"]) - k / n)
        axL.errorbar(xpos, vr, yerr=[vlo, vhi], color=color, marker=mk, ls=ls,
                     capsize=3, label=label)
        # min-dist median + IQR
        mm = [fnum(r["min_median"]) for _, r in data]
        qlo = [fnum(r["min_median"]) - fnum(r["min_q25"]) for _, r in data]
        qhi = [fnum(r["min_q75"]) - fnum(r["min_median"]) for _, r in data]
        axR.errorbar(xpos, mm, yerr=[qlo, qhi], color=color, marker=mk, ls=ls,
                     capsize=3, label=label)

    axL.set_xlabel(xlabel); axL.set_ylabel("Collision-threshold violation rate")
    axL.set_ylim(-0.05, 1.05); axL.grid(True, ls=":", alpha=0.5)
    axR.axhline(COL, color="red", ls="--", lw=1.5, label="Collision threshold (1.0 m)")
    axR.set_xlabel(xlabel); axR.set_ylabel("Steady min inter-follower distance [m]")
    axR.grid(True, ls=":", alpha=0.5)
    if not xs_are_numeric:
        # カテゴリ軸ラベル
        any_cond = next(iter(groups.values()))
        labels = [d[1]["cell"] for d in any_cond]
        for ax in (axL, axR):
            ax.set_xticks(range(len(labels))); ax.set_xticklabels(labels)
    axL.legend(fontsize=8); axR.legend(fontsize=8)
    fig.tight_layout()
    for ext in ("png", "pdf"):
        fig.savefig(f"{outstem}.{ext}", dpi=150, bbox_inches="tight")
    plt.close(fig)
    print(f"[fig] {outstem}.png (+.pdf)")


def combined_figure(sweeps, outstem):
    """sweeps: {axis: (groups, xlabel)} for axes present. 2行×3列の一枚図。
       上段=違反率(+Wilson), 下段=min-dist 中央値(+IQR)。列=noise/latency/dropout。"""
    axes_order = [a for a in ("noise", "latency", "dropout") if a in sweeps]
    ncol = len(axes_order)
    if ncol == 0:
        return
    fig, axs = plt.subplots(2, ncol, figsize=(4.0 * ncol, 7.2), squeeze=False)
    for j, axis in enumerate(axes_order):
        groups, xlabel = sweeps[axis]
        axV, axM = axs[0][j], axs[1][j]
        for cond, (label, color, mk, ls) in CL.items():
            if cond not in groups:
                continue
            data = groups[cond]
            xs = [d[0] for d in data]
            vr, vlo, vhi, mm, qlo, qhi = [], [], [], [], [], []
            for _, r in data:
                k, n = parse_breach(r["breach"]); vr.append(k / n)
                vlo.append(k / n - fnum(r["wilson_lo"])); vhi.append(fnum(r["wilson_hi"]) - k / n)
                mm.append(fnum(r["min_median"]))
                qlo.append(fnum(r["min_median"]) - fnum(r["min_q25"]))
                qhi.append(fnum(r["min_q75"]) - fnum(r["min_median"]))
            axV.errorbar(xs, vr, yerr=[vlo, vhi], color=color, marker=mk, ls=ls, capsize=3, label=label)
            axM.errorbar(xs, mm, yerr=[qlo, qhi], color=color, marker=mk, ls=ls, capsize=3, label=label)
        axV.set_ylim(-0.05, 1.05); axV.grid(True, ls=":", alpha=0.5)
        axM.axhline(COL, color="red", ls="--", lw=1.5)
        axM.grid(True, ls=":", alpha=0.5); axM.set_xlabel(xlabel)
        if j == 0:
            axV.set_ylabel("Collision-threshold violation rate")
            axM.set_ylabel("Steady min inter-follower distance [m]")
        axV.set_xticklabels([])
    axs[0][0].legend(fontsize=8)
    fig.tight_layout()
    for ext in ("png", "pdf"):
        fig.savefig(f"{outstem}.{ext}", dpi=150, bbox_inches="tight")
    plt.close(fig)
    print(f"[fig] {outstem}.png (+.pdf)")


def main():
    rows = load(SUM)
    os.makedirs(IMG, exist_ok=True)
    did = False
    sweeps = {}
    for axis, xlabel in [("noise", "Position-noise std NOISE_POS_STD [m]"),
                         ("latency", "Commanded latency LATENCY_MS [ms]"),
                         ("dropout", "Dropout probability DROPOUT_P [-]")]:
        g = sweep_rows(rows, axis)
        if g:
            two_panel(g, xlabel, True, os.path.join(IMG, f"robust_{axis}"))
            sweeps[axis] = (g, xlabel)
            did = True
    # 1枚版（2行×3列）。掃引が1つ以上あれば出す。
    if sweeps:
        combined_figure(sweeps, os.path.join(IMG, "robust_combined"))
    # 任意セルの条件別比較（pilot: clean/combo_mod 等）。掃引に入らないセルを横並び。
    cells_present = []
    seen = set()
    for r in rows:
        if r["cell"] not in seen:
            seen.add(r["cell"]); cells_present.append(r["cell"])
    if len(cells_present) >= 1:
        groups = {}
        for cond in CL:
            data = []
            for cell in cells_present:
                rr = [r for r in rows if r["cond"] == cond and r["cell"] == cell]
                if rr:
                    data.append((cell, rr[0]))
            if data:
                groups[cond] = data
        if groups:
            two_panel(groups, "Condition", False, os.path.join(IMG, "robust_cells"))
            did = True
    if not did:
        print("[!] 描画対象なし（summary が空?）")


if __name__ == "__main__":
    main()
