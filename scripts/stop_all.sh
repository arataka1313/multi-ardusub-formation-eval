#!/bin/bash

echo "======================================================="
echo " すべての群制御プロセスとSITLを安全に停止します..."
echo "======================================================="

# Pythonスクリプトの停止
pkill -f udp_master.py
pkill -f udp_pos1.py
pkill -f udp_pos2.py
pkill -f udp_pos3.py

# ArduPilot / MAVProxy / SITLの停止
pkill -f sim_vehicle.py
pkill -f mavproxy.py
pkill -f ardusub

# tmuxセッションのクローズ
tmux kill-session -t swarm 2>/dev/null

echo " ➔ すべてのプロセスを正常に終了しました。"
echo "======================================================="