#!/usr/bin/env bash
# ============================================================================
# Experiment 5 — holonomic (mode 46) vs non-holonomic (mode 40) followers
#                (paper Fig. 6, Fig. 7)                          [data/exp5_holonomic]
#   R_cmd = 10 m, v_cmd = 0.5, 1.0, 1.5, 2.0 m/s, K = 5 per speed and mode, 200 s,
#   clean (no disturbance), APF on.
#   The follower mode is passed to the bridges through python_ws/follow_mode.txt and the
#   planner settings through run_config.env (read once by udp_master.py).
#
#   The paper data were produced with  K=5 FRESH=1 ./sweep_holo.sh
#   Release changes: FRESH / rm -rf removed (stops if OUT_ROOT exists); paths via common.sh.
#
#   Output: $OUT_ROOT/<nonholo|holo>/sp<S>/rep<k>/{..., requested_mode.txt}
# ============================================================================
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"

K="${K:-5}"
DUR="${DUR:-200}"
R_CMD="${R_CMD:-1000}"
SPEEDS="${SPEEDS:-50 100 150 200}"
MODES="${MODES:-nonholo:40 holo:46}"
OUT_ROOT=${OUT_ROOT:-"$REPO/new_runs/exp5_holonomic"}

check_requirements
check_clean_workspace
prepare_out_root "$OUT_ROOT"

echo "=================================================="
echo " Experiment 5 (holonomic)  K=${K} DUR=${DUR}s  R_cmd=${R_CMD}cm"
echo "  SPEEDS=[${SPEEDS}]  MODES=[${MODES}]  -> $OUT_ROOT"
echo "=================================================="

_VERIFIED=0
run_one() {
  local mname="$1" mnum="$2" sp="$3" rep="$4"
  set_follow_mode "$mnum"
  {
    echo "NOISE_TARGET=none"
    echo "NOISE_POS_STD=0"
    echo "NOISE_VEL_STD=0"
    echo "LATENCY_MS=0"
    echo "DROPOUT_P=0"
    echo "ROBUST_SEED="
    echo "BASELINE_A=0"
    echo "APF_ENABLE=1"
    echo "TEST_WP_SPEED=${sp}"
    echo "TEST_CIRCLE_RADIUS=${R_CMD}"
    echo "FOLLOW_KP=0.30"
    echo "RUN_TYPE=holo_sweep"
    echo "CONDITION_NAME=${mname}/sp${sp}"
  } > "$RUN_DIR/python_ws/run_config.env"

  echo "  -- ${mname}(mode ${mnum}) sp${sp} rep ${rep}/${K} --"
  "$SCRIPTS/start_all.sh" circle
  echo "     collecting ${DUR}s..."
  sleep "$DUR"
  "$SCRIPTS/stop_all.sh"
  sleep 3

  local dest="$OUT_ROOT/${mname}/sp${sp}/rep${rep}"
  collect_logs "$dest"
  [ -d "$dest" ] && echo "$mnum" > "$dest/requested_mode.txt"

  if [ "${_VERIFIED}" != "1" ] && [ -f "$dest/run_metadata.json" ]; then
    if grep -q '"condition_name": *""' "$dest/run_metadata.json"; then
      "$SCRIPTS/stop_all.sh" 2>/dev/null
      die "settings did not reach the planner (empty condition_name). Run 'tmux kill-server' and retry."
    fi
    _VERIFIED=1
    echo "  [ok] settings reached the planner (follow_mode=${mnum})"
  fi
}

for mode in $MODES; do
  mname="${mode%%:*}"
  mnum="${mode##*:}"
  for sp in $SPEEDS; do
    for rep in $(seq 1 "$K"); do
      run_one "$mname" "$mnum" "$sp" "$rep"
    done
  done
done
echo "done -> $OUT_ROOT"
