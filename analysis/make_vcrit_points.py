#!/usr/bin/env python3
"""Regenerate vcrit_points.csv from the radius-speed sweep (Experiment 3).

Added for the public release. It reuses plot_vcrit.py's own functions
(collect() and vcrit_at()), so the v_crit values are exactly the ones that
plot_vcrit.py plots in Fig. 4(a) and prints for Table 3.

Output columns (the format read by analyze_vcrit_fit.py / analyze_vcrit_censored.py):
    R      measured orbit radius [m] (mean over the speeds of that radius row)
    vcrit  interpolated v_crit [m/s] (kind=collapse), or the highest measured
           speed at which the formation was still maintained (kind=censored,
           i.e. a right-censored lower bound v_crit >= value)
    kind   collapse | censored

Run from the analysis workspace (the directory that contains python_ws/),
as run_analysis.sh does:
    python3 <analysis>/make_vcrit_points.py [out.csv] [--thresh 0.60] [--full-precision]

By default R is rounded to 1 decimal and vcrit to 2 decimals, i.e. the values
printed in Table 3. The bootstrap interval reported in the paper was computed
from these values (analyze_vcrit_fit.py, seed 0). --full-precision keeps all digits.
"""
import argparse
import csv
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import plot_vcrit as pv  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out", nargs="?", default="vcrit_points.csv")
    ap.add_argument("--thresh", type=float, default=pv.SHAPE_THRESH)
    ap.add_argument("--full-precision", action="store_true",
                    help="do not round to Table 3 precision (R: 1 decimal, vcrit: 2 decimals)")
    args = ap.parse_args()

    cells, agg = pv.collect()
    if not cells:
        sys.exit(f"[error] no R*_S*_rep* under {pv.ROOT}")
    pts = pv.vcrit_at(cells, agg, args.thresh)

    kind_of = {"": "collapse", ">=": "censored"}
    with open(args.out, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["R", "vcrit", "kind"])
        for Rm, vc, cen in pts:
            if cen not in kind_of:
                # "<=" = collapsed even at the slowest speed; not handled by the fit scripts
                sys.exit(f"[error] R={Rm:.2f}: collapsed at all speeds (cen='<='); cannot export")
            if not args.full_precision:
                Rm, vc = round(Rm, 1), round(vc, 2)
            w.writerow([repr(float(Rm)), repr(float(vc)), kind_of[cen]])
            print(f"R={Rm:6.2f} m  vcrit={cen}{vc:.3f} m/s  ({kind_of[cen]})")
    prec = "full precision" if args.full_precision else "Table 3 precision (R 1, vcrit 2 decimals)"
    print(f"[csv] {args.out}  (threshold {args.thresh:.2f} m, {prec})")


if __name__ == "__main__":
    main()
