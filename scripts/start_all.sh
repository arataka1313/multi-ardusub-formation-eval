#!/bin/bash
# ============================================================================
# start_all.sh — start 4 ArduSub SITL instances, 3 follower bridges and the planner
#                in a tmux session "swarm".
#   ./scripts/start_all.sh [leader mode, default manual; the experiments use "circle"]
#
# Release version of the original start_all.sh. Changes: absolute paths replaced by
# $ARDUPILOT_DIR / $RUN_DIR / $PLANNER (scripts/common.sh); the GCS address can be set
# with GCS_IP. Spawn positions, SITL options and start order are unchanged.
# Requires the planner/bridges and the custom firmware, which are not part of this
# repository (available on request, see README).
# ============================================================================
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"
check_planner

# GCS (e.g. QGroundControl on the Windows host under WSL2). Default: WSL host IP as before.
WIN_IP=${GCS_IP:-$(ip route | awk '/default/ {print $3; exit}')}
REQ_MODE=${1:-"manual"}

echo "======================================================="
echo " GCS IP: $WIN_IP"
echo " Starting 4 vehicles on a grid; leader start mode: ${REQ_MODE^^}"
echo "======================================================="

# Clean up stray processes
pkill -f sim_vehicle.py
pkill -f mavproxy.py
pkill -f ardusub
pkill -f udp_master.py
pkill -f udp_pos

SESSION_NAME="swarm"
tmux kill-session -t $SESSION_NAME 2>/dev/null

# --- grid spawn parameters ---
BASE_LAT=26.223160
BASE_LON=127.311715
SPACING=5.0  # initial spacing between vehicles [m]

echo "-> 1. Starting 4 SITL instances on a 2x2 grid..."
SIM="$ARDUPILOT_DIR/Tools/autotest/sim_vehicle.py"
for i in {0..3}; do
    ROW=$((i / 2))
    COL=$((i % 2))
    OFFSET_N=$(echo "$ROW * $SPACING * 0.000009" | bc -l)
    OFFSET_E=$(echo "$COL * $SPACING * 0.000010" | bc -l)
    LAT=$(echo "$BASE_LAT + $OFFSET_N" | bc -l)
    LON=$(echo "$BASE_LON + $OFFSET_E" | bc -l)
    N=$((i+1))
    mkdir -p "$RUN_DIR/sitl_run/sub${N}"
    CMD="cd '$RUN_DIR' && '$SIM' -v ArduSub -f vectored -I $i -l ${LAT},${LON},0,90 --no-rebuild -w --use-dir='$RUN_DIR/sitl_run/sub${N}' --add-param-file='$SCRIPTS/sitl_params/sub${N}.parm' --out=udp:$WIN_IP:14550"
    if [ $i -eq 0 ]; then
        tmux new-session -d -s $SESSION_NAME -n "leader_sitl"
        tmux send-keys -t "$SESSION_NAME:0" "$CMD" C-m
    else
        tmux new-window -t $SESSION_NAME -n "sub${i}_sitl"
        tmux send-keys -t "$SESSION_NAME:${i}" "$CMD" C-m
    fi
    echo "  -> vehicle ${N} (ID ${i}) at [row ${ROW}, col ${COL}]"
    sleep 1
done

echo "-> 2. Waiting 15 s for SITL initialisation..."
sleep 15

echo "-> 3. Starting follower bridges..."
for i in {1..3}; do
    tmux new-window -t $SESSION_NAME -n "py_pos${i}"
    tmux send-keys -t "$SESSION_NAME:$((i+3))" "cd '$RUN_DIR' && python3 '$PLANNER/udp_pos${i}.py'" C-m
    sleep 1
done

sleep 1
tmux new-window -t $SESSION_NAME -n "py_master"
tmux send-keys -t "$SESSION_NAME:7" "cd '$RUN_DIR' && python3 '$PLANNER/udp_master.py' $REQ_MODE" C-m

echo "======================================================="
echo " All processes started (grid spacing ${SPACING} m)."
echo " Attach:   tmux a -t $SESSION_NAME"
echo " Stop all: ./scripts/stop_all.sh"
echo "======================================================="
