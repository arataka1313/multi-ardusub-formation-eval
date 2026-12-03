#!/bin/bash
# ============================================================================
# Experiment 3 — radius-speed sweep (paper Fig. 3, Fig. 4, Table 4) [data/exp3_radius_speed_sweep]
#   R_cmd = 4, 6, 8, 12, 16, 20 m  x  v_cmd = 1.0, 1.5, 1.75, 2.0 m/s  x  3 trials = 72 trials,
#   120 s per trial, proposed method with APF.
#
#   Release changes: the sed rewrite of the gain + rebuild was replaced by a firmware check
#   (Kp = 0.30, the value the original wrote); FRESH / rm -rf and the "skip existing" resume
#   were removed (stops if OUT_ROOT exists); the analysis call at the end was removed.
#
#   Output: $OUT_ROOT/R<cm>_S<cm/s>_rep<k>/proposed_apf/{Leader,Follower1-3}.csv ...
# ============================================================================
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"

RADII=(400 600 800 1200 1600 2000)   # cm = 4, 6, 8, 12, 16, 20 m
SPEEDS=(100 150 175 200)             # cm/s (commanded; measured speed saturates, analysis uses measured)
N_REPEATS=${N_REPEATS:-3}
DUR=${DUR:-120}
OUT_ROOT=${OUT_ROOT:-"$REPO/new_runs/exp3_radius_speed_sweep"}

check_requirements
check_clean_workspace
prepare_out_root "$OUT_ROOT"
set_follow_mode 40

export APF_ENABLE=1; export BASELINE_A=0
total=$(( ${#RADII[@]} * ${#SPEEDS[@]} * N_REPEATS )); i=0
for R in "${RADII[@]}"; do
    export TEST_CIRCLE_RADIUS=$R
    for S in "${SPEEDS[@]}"; do
        export TEST_WP_SPEED=$S
        for ((rep=1; rep<=N_REPEATS; rep++)); do
            i=$((i+1))
            echo "== [$i/$total] R=${R}cm S=${S}cm/s rep=${rep} (APF ON)"
            "$SCRIPTS/start_all.sh" circle &
            sleep "$DUR"
            "$SCRIPTS/stop_all.sh"; sleep 5
            collect_logs "$OUT_ROOT/R${R}_S${S}_rep${rep}/proposed_apf"
        done
    done
done
unset TEST_CIRCLE_RADIUS TEST_WP_SPEED APF_ENABLE BASELINE_A
echo "done -> $OUT_ROOT"
