#!/bin/bash
# ============================================================================
# Experiment 2 — speed sweep (paper Table 3)                  [data/exp2_speed_sweep]
#   R_cmd = 10 m (planner default), v_cmd = 0.5, 1.0, 1.5, 2.0 m/s, 3 trials each,
#   120 s per trial, proposed method with APF.
#
#   Original: archive_scripts/auto_speed_test.sh. Release changes: the sed rewrite of the
#   gain + rebuild was replaced by a check that the firmware has Kp = 0.30 (the value the
#   original script wrote); rm -rf of the output folder removed (stops if OUT_ROOT exists);
#   the analysis call at the end was removed (see analysis/run_analysis.sh).
#
#   Output: $OUT_ROOT/speed<S>_rep<k>/proposed_apf/{Leader,Follower1-3}.csv ...
# ============================================================================
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"

SPEEDS=(50 100 150 200)          # cm/s = 0.5, 1.0, 1.5, 2.0 m/s
N_REPEATS=${N_REPEATS:-3}
DUR=${DUR:-120}
OUT_ROOT=${OUT_ROOT:-"$REPO/new_runs/exp2_speed_sweep"}

check_requirements
check_clean_workspace
prepare_out_root "$OUT_ROOT"
set_follow_mode 40

export APF_ENABLE=1
export BASELINE_A=0
unset TEST_CIRCLE_RADIUS          # planner default 1000 cm = 10 m, as in the original run

for spd in "${SPEEDS[@]}"; do
    export TEST_WP_SPEED=$spd
    for ((REP=1; REP<=N_REPEATS; REP++)); do
        echo "== speed ${spd} cm/s  rep ${REP}/${N_REPEATS}  (APF ON)"
        "$SCRIPTS/start_all.sh" circle &
        sleep "$DUR"
        "$SCRIPTS/stop_all.sh"
        sleep 5
        collect_logs "$OUT_ROOT/speed${spd}_rep${REP}/proposed_apf"
    done
done
unset TEST_WP_SPEED APF_ENABLE BASELINE_A
echo "done -> $OUT_ROOT"
