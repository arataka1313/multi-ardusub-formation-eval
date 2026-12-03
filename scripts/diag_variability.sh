#!/bin/bash
# ============================================================================
# Experiment 1 — high-load ablation (paper Table 1)          [data/exp1_ablation]
#   R_cmd = 10 m, v_cmd = 2.0 m/s, K = 10 trials per condition, 200 s per trial.
#   Conditions: baseline_a      (Baseline A: all followers share one target, no APF)
#               proposed_noapf  (individual diamond targets, APF off)
#               proposed_apf    (individual diamond targets, APF on)
#   Trials are unseeded (independent samples), as in the paper. Optionally
#   SEED_BASE gives rep r the seed SEED_BASE + r.
#
#   The paper data were produced with
#     FRESH=1 K=10 CONDS="baseline_a proposed_noapf proposed_apf" ./diag_variability.sh
#   Release changes: FRESH / rm -rf removed (stops if OUT_ROOT exists); default CONDS =
#   the three paper conditions; paths via scripts/common.sh; bridges pinned to mode 40.
#
#   Output: $OUT_ROOT/<cond>/rep<k>/{Leader,Follower1-3,loop_timing,apf_events}.csv, run_info.txt
# ============================================================================
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"

K=${K:-10}
DUR=${DUR:-200}
CONDS=${CONDS:-"baseline_a proposed_noapf proposed_apf"}
OUT_ROOT=${OUT_ROOT:-"$REPO/new_runs/exp1_ablation"}
export TEST_WP_SPEED=${TEST_WP_SPEED:-200}            # 2.0 m/s
export TEST_CIRCLE_RADIUS=${TEST_CIRCLE_RADIUS:-1000} # 10 m
SEED_BASE=${SEED_BASE:-""}

check_requirements
check_clean_workspace
prepare_out_root "$OUT_ROOT"
set_follow_mode 40

echo "=================================================="
echo " Experiment 1 (ablation)  K=${K}  DUR=${DUR}s  CONDS=[${CONDS}]"
echo "  R_cmd=${TEST_CIRCLE_RADIUS}cm  v_cmd=${TEST_WP_SPEED}cm/s  seed_base=[${SEED_BASE}]"
echo "  -> $OUT_ROOT"
echo "=================================================="

run_one () {
    local cond="$1" rep="$2"
    case "$cond" in
        baseline_a)     export BASELINE_A=1; export APF_ENABLE=0 ;;
        proposed_noapf) export BASELINE_A=0; export APF_ENABLE=0 ;;
        proposed_apf)   export BASELINE_A=0; export APF_ENABLE=1 ;;
        *) echo "  unknown cond: $cond"; return 1 ;;
    esac
    if [ -n "$SEED_BASE" ]; then export RANDOM_SEED=$((SEED_BASE + rep)); else unset RANDOM_SEED; fi
    echo "  -- ${cond}  rep ${rep}/${K}  (seed=${RANDOM_SEED:-none}) --"
    "$SCRIPTS/start_all.sh" circle
    echo "     collecting ${DUR}s..."
    sleep "$DUR"
    "$SCRIPTS/stop_all.sh"
    sleep 5
    collect_logs "$OUT_ROOT/${cond}/rep${rep}"
}

for cond in $CONDS; do
    for ((rep=1; rep<=K; rep++)); do
        run_one "$cond" "$rep"
    done
done
unset BASELINE_A APF_ENABLE TEST_WP_SPEED TEST_CIRCLE_RADIUS RANDOM_SEED
echo "done -> $OUT_ROOT"
