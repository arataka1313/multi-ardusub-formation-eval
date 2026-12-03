#!/usr/bin/env bash
# ============================================================================
# run_analysis.sh — regenerate every table/figure input from the raw logs.
#
#   ./analysis/run_analysis.sh <OUT_DIR>
#
# * OUT_DIR must NOT exist (the script refuses to overwrite anything).
# * The analysis scripts are byte-identical copies of the ones used for the paper
#   (exceptions are listed in README.md). They expect the legacy layout
#   "python_ws/<log folder>" relative to the current directory, so this wrapper
#   builds that layout inside OUT_DIR with read-only symlinks to data/ and runs
#   every script with cwd = OUT_DIR. data/ is never written to.
# ============================================================================
set -euo pipefail

if [ $# -ne 1 ]; then echo "usage: $0 <OUT_DIR (must not exist)>"; exit 2; fi
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "$HERE/.." && pwd)"
OUT="$1"
if [ -e "$OUT" ]; then echo "[stop] $OUT already exists; choose a new directory."; exit 1; fi

mkdir -p "$OUT/python_ws/img"
OUT="$(cd "$OUT" && pwd)"
ln -s "$REPO/data/exp1_ablation"           "$OUT/python_ws/diag_logs"
ln -s "$REPO/data/exp2_speed_sweep"        "$OUT/python_ws/speed_logs"
ln -s "$REPO/data/exp3_radius_speed_sweep" "$OUT/python_ws/rv_logs"
ln -s "$REPO/data/exp4_disturbance"        "$OUT/python_ws/robust_logs"
ln -s "$REPO/data/exp5_holonomic"          "$OUT/python_ws/holo_logs"

export PYTHONDONTWRITEBYTECODE=1   # keep the analysis/ folder free of __pycache__
export MPLBACKEND=Agg
PY="python3"
cd "$OUT"
LOG="$OUT/stdout"; mkdir -p "$LOG"
run () { local name="$1"; shift; echo "== $name"; "$PY" "$@" > "$LOG/$name.txt" 2>&1 || { echo "   FAILED (see $LOG/$name.txt)"; return 1; }; }

# --- Experiment 1: high-load ablation (Table 1) ---------------------------------
run ablation_v2        "$HERE/plot_ablation_v2.py"          # Table 1 values, Wilson CI, ablation_v2.pdf
run variability        "$HERE/analyze_variability.py"       # variability_band.pdf, loop_dt_hist.pdf
# --- Experiment 2: speed sweep (Table 2) ----------------------------------------
run speed_sweep        "$HERE/plot_speed_sweep.py"          # speed_results.csv, speed_vs_rmse.pdf
# --- Experiment 3: radius-speed sweep (Fig. 3, Fig. 4, Table 3) ------------------
run vcrit              "$HERE/plot_vcrit.py"                # feasibility_map, vcrit_vs_radius, vcrit_threshold_sensitivity, rv_results.csv
run vcrit_points       "$HERE/make_vcrit_points.py" vcrit_points.csv                        # Table 3 precision (R 1, v 2 decimals)
run vcrit_points_full  "$HERE/make_vcrit_points.py" vcrit_points_fullprec.csv --full-precision # sensitivity
run vcrit_fit_boot     "$HERE/analyze_vcrit_fit.py" vcrit_points.csv     # censored fit + bootstrap (seed 0, n=2000, sigma 0.03 m/s) = paper values
run vcrit_fit_boot_full "$HERE/analyze_vcrit_fit.py" vcrit_points_fullprec.csv   # same, full-precision input (sensitivity)
run vcrit_censored     "$HERE/analyze_vcrit_censored.py" vcrit_points.csv  # SLSQP censored fit, vcrit_censored_fit.pdf
run vcrit_independent  "$HERE/analyze_vcrit_independent.py"     # per-trial v_crit (supplementary)
for RS in "800 100" "800 200" "1600 200"; do
  set -- $RS
  run "orbit_R$1_S$2" "$HERE/representative_trajectory_steady.py" --R "$1" --S "$2" \
      --out "python_ws/img/representative_trajectory_steady_R$1_S$2.png"
done
# --- Experiment 4: disturbance injection (Fig. 5) --------------------------------
run robustness         "$HERE/analyze_robustness.py" python_ws/robust_logs python_ws/robust_summary.csv
run robustness_plot    "$HERE/plot_robustness.py"   python_ws/robust_summary.csv python_ws/img
# --- Experiment 5: holonomic vs non-holonomic (Fig. 6, Fig. 7) --------------------
run holo               "$HERE/analyze_holo.py"      python_ws/holo_logs python_ws/holo_summary.csv
run holo_plot          "$HERE/plot_holo.py"         python_ws/holo_summary.csv python_ws/img
run holo_traj          "$HERE/plot_holo_traj.py"
# --- Geometry figure (Fig. 2) ------------------------------------------------------
run diamond_geometry   "$HERE/diamond_geometry.py"

echo "done. figures: $OUT/python_ws/img   tables/CSV: $OUT, $OUT/python_ws   stdout: $LOG"
