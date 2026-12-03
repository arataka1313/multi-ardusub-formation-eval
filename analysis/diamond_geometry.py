#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
ひし形隊形の目標幾何 概略図（第4章 図: diamond_geometry）。

Leaderの進行方向 e_parallel と，それに直交する e_perp を基底として，
各Followerの個別目標を Leader 周りのオフセットで定義する：
  F1 = L - (DIST_SIDE/√2) e_parallel - (DIST_SIDE/√2) e_perp   （後方・左）
  F2 = L - (DIST_SIDE/√2) e_parallel + (DIST_SIDE/√2) e_perp   （後方・右）
  F3 = L - DIST_REAR     e_parallel                            （正後方）
DIST_SIDE = 3.0 m, DIST_REAR = 4.24 m (= DIST_SIDE·√2)。
公称機間距離: |F1-F2| = 4.24 m, |F2-F3| = |F3-F1| = 3.0 m（Shape RMSEの基準）。

タイトルは付けない。出力は png と pdf。
"""
import os
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, Arc

DIST_SIDE = 3.0
DIST_REAR = 4.24
s = DIST_SIDE / np.sqrt(2.0)          # ≈ 2.121

# 進行方向を上(+Y)とする局所座標。e_parallel=上, e_perp=右
L  = np.array([0.0, 0.0])
F1 = L + np.array([-s, -s])           # 後方・左
F2 = L + np.array([ s, -s])           # 後方・右
F3 = L + np.array([0.0, -DIST_REAR])  # 正後方

COL = {"L": "black", "F1": "tab:red", "F2": "tab:blue", "F3": "tab:green"}

OUT_PNG = "diamond_geometry.png"

def arrow(ax, p, q, color, ls="-", lw=1.6, alpha=1.0, mut=14):
    ax.add_patch(FancyArrowPatch(p, q, arrowstyle="-|>", mutation_scale=mut,
                                 color=color, lw=lw, ls=ls, alpha=alpha,
                                 shrinkA=0, shrinkB=0, zorder=4))

def main():
    fig, ax = plt.subplots(figsize=(7.2, 7.6))

    # --- 機間距離の辺（Shape RMSEの基準）: 細い実線＋距離ラベル ---
    edges = [(F1, F2, "4.24 m"), (F2, F3, "3.0 m"), (F3, F1, "3.0 m")]
    for a, b, lab in edges:
        ax.plot([a[0], b[0]], [a[1], b[1]], color="0.45", lw=1.4, ls="-", zorder=2)
        mid = (a + b) / 2
        off = np.array([0.0, 0.22]) if abs(a[1]-b[1]) < 1e-6 else \
              (np.array([0.22, 0.0]) if mid[0] > 0 else np.array([-0.22, 0.0]))
        ax.text(mid[0]+off[0], mid[1]+off[1], lab, color="0.30", fontsize=11,
                ha="center", va="center", zorder=6,
                bbox=dict(boxstyle="round,pad=0.12", fc="white", ec="none", alpha=0.85))

    # --- Leader→Follower のオフセットベクトル（破線・色つき）---
    for F, key, lab in [(F1,"F1","r$_1$"), (F2,"F2","r$_2$"), (F3,"F3","r$_3$")]:
        arrow(ax, L, F, COL[key], ls=(0,(5,3)), lw=1.4, alpha=0.85)

    # --- 進行方向(heading)矢印 + 基底 e_parallel, e_perp ---
    arrow(ax, L, L+np.array([0.0, 1.5]), "black", lw=2.4, mut=18)
    ax.text(0.12, 1.5, r"heading $\psi$", fontsize=11, va="center", ha="left")
    arrow(ax, L, L+np.array([0.0, 0.9]), "0.35", lw=1.4, mut=12)
    ax.text(-0.15, 0.78, r"$e_\parallel$", fontsize=12, color="0.25", ha="right", va="center")
    arrow(ax, L, L+np.array([0.9, 0.0]), "0.35", lw=1.4, mut=12)
    ax.text(0.95, 0.16, r"$e_\perp$", fontsize=12, color="0.25", ha="left", va="center")

    # --- 機体マーカー＋ラベル ---
    pts = [(L,"L","Leader"), (F1,"F1","Follower 1"), (F2,"F2","Follower 2"), (F3,"F3","Follower 3")]
    for p, key, name in pts:
        ax.scatter(*p, s=240, color=COL[key], zorder=5, edgecolor="white", linewidth=1.5)
        ax.text(*p, key[0] if key=="L" else key[1], color="white", fontsize=10.5,
                ha="center", va="center", zorder=6, fontweight="bold")
    # 機体名ラベル（マーカー脇）
    ax.text(L[0]+0.28, L[1]+0.05, "Leader", color=COL["L"], fontsize=11, va="center")
    ax.text(F1[0]-0.30, F1[1], "Follower 1", color=COL["F1"], fontsize=11, ha="right", va="center")
    ax.text(F2[0]+0.30, F2[1], "Follower 2", color=COL["F2"], fontsize=11, ha="left", va="center")
    ax.text(F3[0], F3[1]-0.35, "Follower 3", color=COL["F3"], fontsize=11, ha="center", va="top")

    # --- Leaderからのオフセット距離ラベル ---
    ax.text((L[0]+F1[0])/2-0.15, (L[1]+F1[1])/2, "3.0 m", color=COL["F1"], fontsize=10,
            ha="right", va="center", rotation=45)
    ax.text((L[0]+F2[0])/2+0.15, (L[1]+F2[1])/2, "3.0 m", color=COL["F2"], fontsize=10,
            ha="left", va="center", rotation=-45)
    ax.text(0.30, -3.05, "4.24 m", color=COL["F3"], fontsize=10, ha="left", va="center")

    ax.set_xlabel(r"$e_\perp$ (cross-track) [m]", fontsize=12)
    ax.set_ylabel(r"$e_\parallel$ (along-track, forward) [m]", fontsize=12)
    ax.set_aspect("equal", adjustable="datalim")
    ax.grid(True, ls="--", alpha=0.4)
    ax.set_xlim(-3.6, 3.6)
    ax.set_ylim(-5.4, 2.1)
    # タイトルは付けない（ユーザ指定）
    plt.tight_layout()
    plt.savefig(OUT_PNG, dpi=150); plt.savefig(OUT_PNG.replace(".png", ".pdf"))
    print(f"OK: {OUT_PNG}（同名.pdfも生成）")

if __name__ == "__main__":
    main()
