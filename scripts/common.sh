# shellcheck shell=bash
# ============================================================================
# common.sh — shared settings for the experiment runners (sourced, not executed).
#
# Required:
#   ARDUPILOT_DIR  ArduPilot tree containing the custom ArduSub firmware (follower modes 40/46)
#                  with the SITL binary built at build/sitl/bin/ardusub. The custom firmware is
#                  NOT part of this repository (it contains third-party code); it is available
#                  from the corresponding author on request (see README).
#   PLANNER_DIR    folder with the planner and bridges (udp_master.py, udp_pos1.py-udp_pos3.py).
#                  NOT part of this repository (it contains third-party code); available from
#                  the corresponding author on request (see README). Default: <repo>/planner.
# Optional:
#   RUN_DIR        working directory of the planner (default: <repo>/run).
#                  The planner/bridges use the legacy relative paths
#                  python_ws/logs_csv, python_ws/run_config.env and python_ws/follow_mode.txt,
#                  so they are always started with cwd = $RUN_DIR.
#   OUT_ROOT       where a runner stores the new logs (default: <repo>/new_runs/<experiment>).
#                  A runner STOPS if OUT_ROOT already exists; nothing is ever deleted
#                  or overwritten.
# ============================================================================
set -u

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SCRIPTS="$REPO/scripts"
PLANNER="${PLANNER_DIR:-$REPO/planner}"
: "${ARDUPILOT_DIR:?set ARDUPILOT_DIR to the ArduPilot tree with the custom ArduSub firmware (see README)}"
ARDUPILOT_DIR="$(cd "$ARDUPILOT_DIR" && pwd)"
RUN_DIR="${RUN_DIR:-$REPO/run}"
mkdir -p "$RUN_DIR/python_ws"
RUN_DIR="$(cd "$RUN_DIR" && pwd)"
export REPO SCRIPTS PLANNER ARDUPILOT_DIR RUN_DIR

die () { echo "[stop] $*" >&2; exit 1; }

CONTACT="k268470@ie.u-ryukyu.ac.jp"

# The planner and bridges are not published; stop with an explanation if they are missing.
check_planner () {
    local f missing=""
    for f in udp_master.py udp_pos1.py udp_pos2.py udp_pos3.py; do
        [ -f "$PLANNER/$f" ] || missing="$missing $f"
    done
    [ -z "$missing" ] || die "planner/bridge files not found in $PLANNER:$missing
       The planner and follower bridges are not included in this repository (they contain
       third-party code). They are available from the corresponding author on request
       ($CONTACT). Put them in <repo>/planner/ or set PLANNER_DIR.
       The published logs can be analysed without them: ./analysis/run_analysis.sh <OUT>"
    echo "[check] planner/bridges found in $PLANNER"
}

# Everything a simulation run needs (planner + firmware).
check_requirements () { check_planner; check_firmware; }

# Checks before a simulation run.
#  - The SITL binary must exist; a stock ArduSub cannot run these experiments (no modes 40/46).
#  - The follower gain is a constant in the firmware source (Kp = 0.30, see README).
#    If the source is available it is checked; if only a binary was provided, a warning is
#    printed and the run continues (the gain cannot be checked from the binary).
check_firmware () {
    local bin="$ARDUPILOT_DIR/build/sitl/bin/ardusub"
    local src="$ARDUPILOT_DIR/ArduSub/control_follow.cpp"
    [ -x "$bin" ] || die "SITL binary not found: $bin
       These experiments need the custom ArduSub firmware with follower modes 40/46, which is
       not included in this repository (available from the corresponding author on request,
       $CONTACT).
       The published logs can be analysed without it: ./analysis/run_analysis.sh <OUT>"
    local defs="$ARDUPILOT_DIR/ArduSub/defines.h"
    if [ -f "$defs" ] && ! { grep -q 'FOLLOW *= *40' "$defs" && grep -q 'FOLLOW_HOLO *= *46' "$defs"; }; then
        die "$defs has no follower modes 40/46: this looks like a stock ArduSub tree.
       The custom firmware is available from the corresponding author on request ($CONTACT)."
    fi
    if [ -f "$src" ]; then
        grep -q 'forward = FM_distance\*0.30;' "$src" \
            || die "$src does not contain the follower gain used in the paper (Kp = 0.30)"
        echo "[check] follower gain Kp = 0.30 found in $src"
    else
        echo "[warn] $src not found; cannot verify the follower gain (paper: Kp = 0.30). Continuing."
    fi
}

# Refuse to write into an existing output folder (no overwrite, no rm -rf).
prepare_out_root () {
    local root="$1"
    [ -e "$root" ] && die "$root already exists. Choose another OUT_ROOT; existing data is never overwritten."
    mkdir -p "$root"
}

# A leftover logs_csv would be mixed into the next trial: stop instead of deleting it.
check_clean_workspace () {
    [ -e "$RUN_DIR/python_ws/logs_csv" ] \
        && die "$RUN_DIR/python_ws/logs_csv exists (leftover from an interrupted run). Move it away first."
    return 0
}

# Move the planner's logs_csv of the trial that just finished to <dest> (dest must not exist).
collect_logs () {
    local dest="$1"
    [ -e "$dest" ] && die "$dest already exists"
    if [ -d "$RUN_DIR/python_ws/logs_csv" ]; then
        mkdir -p "$(dirname "$dest")"
        mv "$RUN_DIR/python_ws/logs_csv" "$dest"
        echo "     saved -> $dest"
    else
        echo "     WARN: $RUN_DIR/python_ws/logs_csv not found (trial missing)"
    fi
}

# Follower bridge mode: 40 = non-holonomic FOLLOW, 46 = FOLLOW_HOLO.
set_follow_mode () { echo "$1" > "$RUN_DIR/python_ws/follow_mode.txt"; }
