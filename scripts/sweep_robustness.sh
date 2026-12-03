#!/bin/bash
# ============================================================================
# Experiment 4 — disturbance injection (paper Fig. 5)          [data/exp4_disturbance]
#   Operating point R_cmd = 10 m, v_cmd = 2.0 m/s; APF off / on; K = 10 per cell; 200 s.
#   Cells (label:NOISE_POS_STD[m]:LATENCY_MS:DROPOUT_P:NOISE_VEL_STD):
#     clean, noise 0.25/0.5/1.0 m, latency 250/500/1000 ms, dropout 0.1/0.3, combo (0.5 m+500 ms+0.1)
#   Injection is done in udp_master.py:
#     LATENCY_MS : delay buffer, the stale target is sent every cycle
#     DROPOUT_P  : with probability p the previous target is held
#     NOISE_*    : Gaussian noise on the leader position read by the planner and on
#                  the follower positions used by the APF (NOISE_TARGET=both)
#     Leader.csv / FollowerN.csv always contain the true values; noisy_state.csv and
#     sent_targets.csv record what the controller saw / sent.
#   Seeds: ROBUST_SEED = 20260612 + cell_index*10000 + cond_index*1000 + rep
#          (cond_index: proposed_noapf=0, proposed_apf=1), as in the paper data.
#
#   The paper data were produced with  MODE=prod FRESH=1 ./sweep_robustness.sh
#   Release changes: default MODE=prod; FRESH / rm -rf removed (stops if OUT_ROOT exists);
#   paths via scripts/common.sh; bridges pinned to mode 40.
#
#   Output: $OUT_ROOT/<cond>/<cell>/rep<k>/{..., noisy_state.csv, sent_targets.csv, run_metadata.json}
# ============================================================================
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"

MODE=${MODE:-prod}                       # prod (paper) | pilot
DUR=${DUR:-200}
CONDS=${CONDS:-"proposed_noapf proposed_apf"}
OUT_ROOT=${OUT_ROOT:-"$REPO/new_runs/exp4_disturbance"}

export TEST_WP_SPEED=${TEST_WP_SPEED:-200}
export TEST_CIRCLE_RADIUS=${TEST_CIRCLE_RADIUS:-1000}
export NOISE_TARGET=${NOISE_TARGET:-both}
export FOLLOW_KP=${FOLLOW_KP:-0.30}      # recorded in run_metadata only (gain is in firmware)
export RUN_TYPE=robustness
SEED_BASE=${SEED_BASE:-20260612}

PILOT_CELLS="clean:0:0:0:0 combo_mod:0.5:500:0.1:0"
PROD_CELLS="clean:0:0:0:0 \
noise0p25:0.25:0:0:0 noise0p5:0.5:0:0:0 noise1p0:1.0:0:0:0 \
lat250:0:250:0:0 lat500:0:500:0:0 lat1000:0:1000:0:0 \
drop0p1:0:0:0.1:0 drop0p3:0:0:0.3:0 \
combo:0.5:500:0.1:0"
REPCOMBO_CELL="repcombo:0.4:500:0.1:0.05"   # optional, not used in the paper

if [ "$MODE" = "prod" ]; then
    K=${K:-10}; CELLS="$PROD_CELLS"
    [ "${INCLUDE_REPCOMBO:-0}" = "1" ] && CELLS="$CELLS $REPCOMBO_CELL"
else
    K=${K:-3};  CELLS="$PILOT_CELLS"
fi

check_requirements
check_clean_workspace
prepare_out_root "$OUT_ROOT"
set_follow_mode 40

echo "=================================================="
echo " Experiment 4 (disturbance)  MODE=${MODE}  K=${K}  CONDS=[${CONDS}]"
echo "  CELLS=[${CELLS}]  -> $OUT_ROOT"
echo "=================================================="

cond_idx () { case "$1" in proposed_noapf) echo 0;; proposed_apf) echo 1;; baseline_a) echo 2;; *) echo 9;; esac; }
_VERIFIED=0

run_one () {
    local cond="$1" label="$2" npos="$3" lat="$4" drop="$5" nvel="$6" rep="$7" cellpos="$8"
    case "$cond" in
        proposed_noapf) export BASELINE_A=0; export APF_ENABLE=0 ;;
        proposed_apf)   export BASELINE_A=0; export APF_ENABLE=1 ;;
        baseline_a)     export BASELINE_A=1; export APF_ENABLE=0 ;;
        *) echo "  unknown cond: $cond"; return 1 ;;
    esac
    export NOISE_POS_STD="$npos" LATENCY_MS="$lat" DROPOUT_P="$drop" NOISE_VEL_STD="$nvel"
    export CONDITION_NAME="${cond}/${label}"
    if [ -n "$SEED_BASE" ]; then
        export ROBUST_SEED=$(( SEED_BASE + cellpos*10000 + $(cond_idx "$cond")*1000 + rep ))
    else
        unset ROBUST_SEED
    fi
    echo "  -- ${cond} [${label}] N=${npos} L=${lat} D=${drop} V=${nvel} rep ${rep}/${K} (seed=${ROBUST_SEED:-none}) --"
    # tmux windows do not inherit this shell's environment reliably, so the settings are
    # passed through run_config.env, which udp_master.py reads once and deletes.
    {
      echo "NOISE_TARGET=${NOISE_TARGET}"
      echo "NOISE_POS_STD=${NOISE_POS_STD}"
      echo "NOISE_VEL_STD=${NOISE_VEL_STD}"
      echo "LATENCY_MS=${LATENCY_MS}"
      echo "DROPOUT_P=${DROPOUT_P}"
      echo "ROBUST_SEED=${ROBUST_SEED:-}"
      echo "BASELINE_A=${BASELINE_A}"
      echo "APF_ENABLE=${APF_ENABLE}"
      echo "TEST_WP_SPEED=${TEST_WP_SPEED}"
      echo "TEST_CIRCLE_RADIUS=${TEST_CIRCLE_RADIUS}"
      echo "FOLLOW_KP=${FOLLOW_KP}"
      echo "RUN_TYPE=${RUN_TYPE}"
      echo "CONDITION_NAME=${CONDITION_NAME}"
    } > "$RUN_DIR/python_ws/run_config.env"
    "$SCRIPTS/start_all.sh" circle
    echo "     collecting ${DUR}s..."
    sleep "$DUR"
    "$SCRIPTS/stop_all.sh"
    sleep 5

    local dest="$OUT_ROOT/${cond}/${label}/rep${rep}"
    collect_logs "$dest"

    # First trial only: check that the settings reached the planner.
    if [ "$_VERIFIED" != "1" ] && [ -f "$dest/run_metadata.json" ]; then
        if grep -q '"condition_name": *""' "$dest/run_metadata.json"; then
            "$SCRIPTS/stop_all.sh" 2>/dev/null
            die "settings did not reach the planner (empty condition_name). Run 'tmux kill-server' and retry."
        fi
        _VERIFIED=1
        echo "  [ok] settings reached the planner"
    fi
}

for cond in $CONDS; do
    cellpos=0
    for cell in $CELLS; do
        IFS=':' read -r label npos lat drop nvel <<< "$cell"
        for ((rep=1; rep<=K; rep++)); do
            run_one "$cond" "$label" "$npos" "$lat" "$drop" "$nvel" "$rep" "$cellpos"
        done
        cellpos=$((cellpos + 1))
    done
done
echo "done -> $OUT_ROOT"
