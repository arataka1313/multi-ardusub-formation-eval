# Multi-ArduSub SITL diamond-formation experiments — data and analysis code

Raw logs and analysis code for the five simulation experiments reported in the paper
"Safety-Margin Robustness of an Underwater Leader–Follower Formation under Positioning Noise, Latency,
and Dropout in Multi-ArduSub SITL" (submitted to *Advanced Robotics*).
Four ArduSub SITL vehicles (one leader in the CIRCLE mode, three followers) are controlled by a central
planner that assigns diamond-formation targets, optionally corrected by an artificial potential field (APF).

> **Status:** prepared for review; not yet published.

**What this repository supports:** recomputing every metric, table and figure of the paper from the
published raw logs (`analysis/run_analysis.sh`, no simulator needed).
**What it does not include:** the modified ArduSub firmware and the planner/bridge programs (see below),
so the simulations themselves cannot be re-run from this repository alone.

## Components not included (available on request)

**The modified ArduSub firmware and the planner/bridge programs include third-party code and are
therefore not published. They are available from the corresponding author on request
(k268470@ie.u-ryukyu.ac.jp).** Their behaviour is described below so that the method can be
re-implemented.

### Modified ArduSub firmware

The experiments used ArduSub SITL (ArduPilot fork point `9fb7ef915e`, ArduSub V4.2.0dev, `vectored`
frame) with custom follower flight modes:

* **Follower mode 40 (non-holonomic).** The follower receives, via a MAVLink `COMMAND_LONG`
  (`MAV_CMD_DO_FOLLOW`, re-used with a project-specific meaning: param1–3 = target N/E/D,
  param4–6 = follower's own N/E/D in the local frame), its target position from the bridge. It turns
  its heading toward the target and drives forward: forward command = Kp · distance with **Kp = 0.30**,
  saturated at 1.0 (normalised thrust), set to zero in a dead band 0.2 m < distance < 1.0 m;
  no lateral thrust; depth by a bang-bang rule (throttle 0 or 0.5). The dead band does not apply below
  0.2 m: there a small proportional command 0.30 · distance (at most about 0.06) remains active, and the
  follower keeps turning toward the target.
* **Follower mode 46 (holonomic).** Same gain, saturation (applied to the 2-D command vector), dead band
  and depth rule, but the heading is held at the direction of motion of the received target (estimated
  from successive target positions, i.e. the formation's direction of travel) and the target error is
  projected onto the body axes, giving surge *and* sway (lateral thrust) commands. The only difference
  from mode 40 is the use of lateral thrust. As in mode 40, below 0.2 m the dead band does not apply and
  small proportional surge/sway commands (0.30 times the error components, at most about 0.06) remain.
* **Leader.** The built-in CIRCLE mode with one change: the yaw target is offset by −90° so that the
  leader faces the direction of travel on the clockwise circle used in all experiments, instead of the
  circle centre (this equals the heading given by the upstream `CIRCLE_OPTIONS` bit
  `FACE_DIRECTION_OF_TRAVEL` for a positive `CIRCLE_RATE`). The commanded circular trajectory (centre,
  radius, rate) is unchanged. Because the SITL vehicle has different drag along body x and y, the
  realised radius and speed can differ from the commanded values; all analyses use the measured leader
  radius and speed.
* SITL parameters: only `SYSID_THISMAV` is set (`scripts/sitl_params/`); everything else is the SITL default.

### Planner and follower bridges

A central planner (Python, DroneKit) runs a 0.2 s loop; one bridge process per follower relays targets to
the vehicle and reports the follower's position back to the planner.

* **Leader command.** The planner sets `CIRCLE_RADIUS` = R_cmd, `CIRCLE_RATE` = (v_cmd / R_cmd) in deg/s and
  `WPNAV_SPEED` = 1.5 v_cmd, and switches the leader to CIRCLE.
* **Target generation.** Each cycle the planner reads the leader position and velocity; the heading ψ is
  atan2 of the leader's horizontal velocity (updated only above 0.05 m/s, otherwise the last value is kept).
  Diamond slots relative to the leader: F1 at ψ + 225° and F2 at ψ + 135°, both 3.0 m from the leader, and
  F3 at ψ + 180°, 4.24 m behind (nominal follower spacing F1–F2 4.24 m, F2–F3 = F3–F1 = 3.0 m).
  **Baseline A** gives all three followers the leader position itself as a common target.
* **APF correction** (proposed method with APF). Each target is shifted by a repulsive term computed from the
  followers' actual positions: for every other follower closer than 2.5 m and for the leader closer than
  1.8 m, a push of gain · (radius − distance) along the separation direction (gain 2.0); the total shift per
  follower is clipped at 3.0 m. The APF does not act in the nominal formation (spacing ≥ 3.0 m).
* **Sending.** Targets are converted to each follower's local frame and sent every cycle over local UDP; the
  bridge forwards target and the follower's current position to the vehicle with `MAV_CMD_DO_FOLLOW`
  (see above) and sends the follower position back to the planner.
* **Disturbance injection** (Experiment 4; all off by default). Applied in the planner, so the logged
  `Leader.csv`/`Follower<i>.csv` always contain true positions:
  * *Position noise* (σ): zero-mean Gaussian noise on the leader position used for target generation and on
    the follower positions used by the APF; the noisy values are logged in `noisy_state.csv`.
  * *Latency* (ms): targets are buffered with their generation time, and each cycle the newest target that
    is at least the specified latency old is sent (so the realised delay is ≥ the setting; per-send delay in
    `sent_targets.csv`). A target is still sent every cycle.
  * *Dropout* (p): each cycle, with probability p the previously sent target is re-sent instead of the new one.
  * Separate seeded random generators are used for noise and dropout (seed in `run_metadata.json`).

## Repository layout

| Folder | Contents |
|---|---|
| `data/` | Raw logs of the five experiments (read-only, 2,706 files, ≈ 158 MB). |
| `analysis/` | Metric, table and figure scripts and `run_analysis.sh`. |
| `scripts/` | Experiment runners, `start_all.sh` / `stop_all.sh`, `common.sh`, SITL parameter files (require the non-published planner and firmware). |

## Experiments and data

All experiments use the leader in the CIRCLE mode (clockwise), followers in mode 40 unless noted,
a 0.2 s planner loop, and metrics over the steady-state interval *t* > 15 s.

| # | Experiment | Conditions | Trials | Data |
|---|---|---|---|---|
| 1 | High-load ablation | R_cmd 10 m, v_cmd 2.0 m/s; Baseline A (common target, no APF) / individual targets without APF / with APF | 3 × 10 = 30, 200 s | `data/exp1_ablation/<cond>/rep<k>/` |
| 2 | Speed sweep | R_cmd 10 m; v_cmd 0.5, 1.0, 1.5, 2.0 m/s; with APF | 4 × 3 = 12, 120 s | `data/exp2_speed_sweep/speed<cm/s>_rep<k>/proposed_apf/` |
| 3 | Radius–speed sweep | R_cmd 4, 6, 8, 12, 16, 20 m × v_cmd 1.0, 1.5, 1.75, 2.0 m/s; with APF | 24 × 3 = 72, 120 s | `data/exp3_radius_speed_sweep/R<cm>_S<cm/s>_rep<k>/proposed_apf/` |
| 4 | Disturbance injection | R_cmd 10 m, v_cmd 2.0 m/s; APF off/on × {clean, position noise σ = 0.25/0.5/1.0 m, latency 250/500/1000 ms, dropout p = 0.1/0.3, combined 0.5 m + 500 ms + 0.1} | 2 × 10 × 10 = 200, 200 s | `data/exp4_disturbance/<proposed_noapf\|proposed_apf>/<cell>/rep<k>/` |
| 5 | Holonomic comparison | R_cmd 10 m; v_cmd 0.5, 1.0, 1.5, 2.0 m/s; mode 40 (`nonholo`) vs mode 46 (`holo`); APF on | 2 × 4 × 5 = 40, 200 s | `data/exp5_holonomic/<nonholo\|holo>/sp<cm/s>/rep<k>/` |

Condition folder names in Experiment 1: `baseline_a`, `proposed_noapf`, `proposed_apf`.
Experiment 4 cell names: `clean`, `noise0p25`, `noise0p5`, `noise1p0`, `lat250`, `lat500`,
`lat1000`, `drop0p1`, `drop0p3`, `combo`.

### Log files (one folder per trial)

| File | Columns | Present in |
|---|---|---|
| `Leader.csv` | `time, north, east` (s, m; local NED, true position) | all |
| `Follower<i>.csv` | `time, north, east, target_n, target_e` (true position and the planner's target) | all |
| `loop_timing.csv` | `wall_t, dt, n_fb_drained, followers_ready` | Exp. 1, 4, 5 |
| `apf_events.csv` | `wall_t, ff_active_directed, leader_active, max_corr_mag, max_corr_post, n_clamped` | Exp. 1, 4, 5 |
| `run_info.txt` | conditions, APF parameters, start time | Exp. 1, 4, 5 |
| `run_metadata.json` | conditions, injection settings, seed | Exp. 4, 5 |
| `noisy_state.csv` | `time, src, true_n, true_e, noisy_n, noisy_e` (what the controller saw) | Exp. 4 (noise cells) |
| `sent_targets.csv` | `time, idx, sent_n, sent_e, fresh_n, fresh_e, dropped, realized_delay_s` | Exp. 4 (latency/dropout cells) |
| `requested_mode.txt` | follower mode (40/46) | Exp. 5 |

Experiments 2 and 3 were run with an earlier planner version that did not write `run_info.txt`;
their conditions are given by the folder names. The raw logs are unmodified copies (file modification
times preserved).

## Reproducing the results from the published logs

Requirements: Python 3.10, numpy, scipy, matplotlib, pandas (versions used: 2.2.6, 1.15.3, 3.10.9, 2.3.3).

```bash
./analysis/run_analysis.sh results/run1      # OUT must not exist; about 1 min
```

The wrapper creates `results/run1/python_ws/` with symlinks to `data/` (the scripts expect the original
layout `python_ws/<log folder>`), runs every script with that folder as working directory, and writes the
stdout of each step to `results/run1/stdout/`. Nothing in `data/` or `analysis/` is modified.
Figures are written to `results/run1/python_ws/img/` (PDF and PNG).

Verification for this release: all summary tables (`ablation_v2_summary.csv`, `variability_summary.csv`,
`speed_results.csv`, `rv_results.csv`, `robust_summary.csv`, `holo_summary.csv`) are byte-identical to the
files generated when the paper was written. Figs. 2, 4, 6 and 7 are pixel-identical to the original renderings;
Figs. 3 and 5 differ from them only in labels and legend placement (see *Changelog*).

### Figures and tables

Numbering of the article submitted to Advanced Robotics.
Script paths are in `analysis/`; `<OUT>` is the folder given to `run_analysis.sh`; figures are in `<OUT>/python_ws/img/`.

| Paper item | Content | Data | Script → output |
|---|---|---|---|
| **Fig. 1** | System architecture | — | Hand-drawn; no script |
| **Fig. 2** | Diamond formation geometry | — | `diamond_geometry.py` → `<OUT>/diamond_geometry.pdf` |
| **Fig. 3** | Formation-feasibility map | Exp. 3 | `plot_vcrit.py` → `feasibility_map.pdf`, `<OUT>/rv_results.csv` |
| **Fig. 4(a)** | v_crit(R) and censored fit | Exp. 3 | `plot_vcrit.py` → `vcrit_vs_radius.pdf` |
| **Fig. 4(b)** | Threshold sensitivity (0.5/0.6/0.7 m) | Exp. 3 | `plot_vcrit.py` → `vcrit_threshold_sensitivity.pdf` |
| **Fig. 5** | Disturbance robustness (violation rate with Wilson 95 % CI, closest approach) | Exp. 4 | `analyze_robustness.py` → `<OUT>/python_ws/robust_summary.csv`; `plot_robustness.py` → `robust_combined.pdf` |
| **Fig. 6** | Closest approach during formation forming vs speed | Exp. 5 | `analyze_holo.py` → `<OUT>/python_ws/holo_summary.csv`; `plot_holo.py` → `holo_transient.pdf` |
| **Fig. 7** | Representative formation-forming trajectories (0.5 m/s) | Exp. 5 | `plot_holo_traj.py` → `holo_repr_traj.pdf` |
| **Table 1** | List of experiments and conditions | — | Not generated from data (see *Experiments and data*) |
| **Table 2** | Reference condition (ablation): Shape RMSE, min inter-follower distance (median, IQR), violations with Wilson 95 % CI, tracking RMSE | Exp. 1 | `plot_ablation_v2.py` → `<OUT>/python_ws/ablation_v2_summary.csv`; `analyze_variability.py` → `<OUT>/python_ws/variability_summary.csv` (adds per-follower tracking RMSE) |
| **Table 3** | Speed sweep: measured speed, Tracking RMSE, Shape RMSE (mean ± SD of 3 trials) | Exp. 2 | `plot_speed_sweep.py` → `<OUT>/speed_results.csv` (per trial) |
| **Table 4** | v_crit(R) per measured radius (interpolated or right-censored) | Exp. 3 | `plot_vcrit.py` (stdout `<OUT>/stdout/vcrit.txt`) → `make_vcrit_points.py` → `<OUT>/vcrit_points.csv` |
| Text (v_crit fit) | v_max = 2.32 m/s, d = 3.80 m, RMS 0.040 m/s; bootstrap 95 % intervals v_max ∈ [2.0, 4.6] m/s, d ∈ [2.6, 14] m | Exp. 3 | `plot_vcrit.py` (point fit); `analyze_vcrit_fit.py` (bootstrap); `analyze_vcrit_censored.py` (cross-check) |

Scripts for supplementary figures not shown in the article:
`plot_ablation_v2.py` → `ablation_v2.pdf` (ablation summary); `analyze_variability.py` → `variability_band.pdf`
(trial-to-trial ensemble of the minimum distance) and `loop_dt_hist.pdf` (control-loop interval);
`plot_speed_sweep.py` → `speed_vs_rmse.pdf` (speed sweep);
`representative_trajectory_steady.py --R 800 --S 100|200`, `--R 1600 --S 200` → representative steady-state orbits;
`plot_holo.py` → `holo_compare.pdf` (steady-state holonomic vs non-holonomic comparison);
`analyze_vcrit_independent.py` → per-trial v_crit (`<OUT>/python_ws/vcrit_independent.csv`).

### Metric definitions (as implemented)

* **Tracking RMSE** — RMS distance between each follower and its planner target (`target_n/e` in `Follower<i>.csv`), *t* > 15 s.
  In Exp. 4 `analyze_robustness.py` also reports it against the target actually sent (`sent_targets.csv`).
* **Shape RMSE** — RMS deviation of the three pairwise follower distances from the nominal diamond
  (F1–F2 4.24 m, F2–F3 3.0 m, F3–F1 3.0 m), each pair compared with its own nominal length (pair-wise correspondence).
* **Minimum inter-follower distance** — minimum over pairs and over *t* > 15 s; a trial violates the collision
  threshold when it falls below the threshold given in the paper. Violation rates use Wilson 95 % score intervals.
* **v_crit(R)** — for each radius row, linear interpolation of the measured speed at which the mean Shape RMSE
  crosses 0.60 m; rows that never cross are right-censored lower bounds. Fit model v_crit = v_max / (1 + d/R),
  censored constrained least squares.

These functions are implemented separately in several scripts (as they were when the paper was written);
they were kept unchanged so that the published numbers are reproduced exactly.

### v_crit fit and bootstrap (random seed)

* The point estimate in the paper (v_max = 2.32 m/s, d = 3.80 m, RMS 0.040 m/s) is the full-precision fit printed
  by `plot_vcrit.py` (also: `analyze_vcrit_fit.py vcrit_points_fullprec.csv` → 2.319, 3.802, 0.0402).
* Bootstrap in `analyze_vcrit_fit.py`: **seed 0** (`numpy.random.default_rng(0)`), 2,000 resamples of the three
  interpolated points with Gaussian noise σ = 0.03 m/s added to each (assumed interpolation uncertainty); the
  three right-censored points are kept as lower bounds; parameter bounds v_max ∈ [0.5, 5], d ∈ [0.1, 20].
* The paper's interval was computed from the values **as printed in Table 4** (R to 1 decimal, v_crit to
  2 decimals; `make_vcrit_points.py` default → `vcrit_points.csv`). Result: v_max 2.30 [2.03, 4.59],
  d 3.66 [2.63, 14.06] → reported as [2.0, 4.6] and [2.6, 14]. (The point fit on these rounded values is
  2.334 / 3.819 / 0.0408.)
* With full-precision input (`vcrit_points_fullprec.csv`): [2.03, 4.46] and [2.64, 13.60].
* The upper ends are sensitive to the seed (seeds 0–19: v_max upper 4.46–4.90, d upper 13.4–15.3 with the
  Table 4 input); the lower ends are stable (2.03–2.04, 2.61–2.69). The upper ends should be read as poorly
  constrained, which is expected with three interpolated points.

## Re-running the simulations (requires the non-published components)

**Re-running the simulations requires the custom ArduSub firmware and the planner/bridge programs, which are
not part of this repository** (available on request, see above). With them, the runners in `scripts/`
reproduce the experiment protocol:

| Experiment | Runner | Original invocation |
|---|---|---|
| 1 | `scripts/diag_variability.sh` | `FRESH=1 K=10 CONDS="baseline_a proposed_noapf proposed_apf" ./diag_variability.sh` |
| 2 | `scripts/auto_speed_test.sh` | `./auto_speed_test.sh` |
| 3 | `scripts/sweep_rv.sh` | `./sweep_rv.sh` |
| 4 | `scripts/sweep_robustness.sh` | `MODE=prod FRESH=1 ./sweep_robustness.sh` |
| 5 | `scripts/sweep_holo.sh` | `K=5 FRESH=1 ./sweep_holo.sh` |

```bash
export ARDUPILOT_DIR=/path/to/ardupilot-with-custom-ardusub   # must contain build/sitl/bin/ardusub
export PLANNER_DIR=/path/to/planner     # udp_master.py, udp_pos1.py-udp_pos3.py (default: ./planner)
./scripts/sweep_holo.sh                 # output: new_runs/exp5_holonomic (must not exist)
```

* Additional requirements: Linux (experiments were run on Ubuntu under WSL2, Windows 11), tmux, bc,
  dronekit 2.9.2, pymavlink 2.4.49, MAVProxy 1.8.74.
* Before a run, `common.sh` checks the requirements and stops with an explanation if the planner/bridge files
  are missing, if the SITL binary is missing, or if the tree is a stock ArduSub without modes 40/46; if the
  firmware source `ArduSub/control_follow.cpp` is present it checks that the follower gain is Kp = 0.30; if only
  a binary is present it prints a warning and continues.
* The planner and bridges run with working directory `$RUN_DIR` (default `run/`) because they use the relative
  paths `python_ws/logs_csv`, `python_ws/run_config.env` and `python_ws/follow_mode.txt`.
* `start_all.sh` kills any running `sim_vehicle.py`, `mavproxy.py`, `ardusub`, `udp_master.py` and `udp_pos*`
  processes and the tmux session `swarm` before starting.
* Runners **stop** if the output folder or a leftover `run/python_ws/logs_csv` exists; they never delete data.
  (The original runners had a `FRESH=1` option and per-condition `rm -rf`; these were removed.)
* SITL is not seeded and the planner runs in wall-clock time, so re-runs reproduce the statistics, not the exact
  trajectories. Experiment 4 noise/latency/dropout use fixed seeds (recorded in `run_metadata.json`).
* GCS output goes to `udp:<host IP>:14550` (WSL host by default; set `GCS_IP` to change).
* Planner ↔ bridge traffic is local UDP (127.0.0.1) serialised with Python `pickle`; do not expose these ports.
  Ports: leader MAVProxy outputs 14550/14551; follower *i* 14550+10*i* / 14551+10*i*; planner → bridges UDP
  22222–22224; bridges → planner feedback 33330.

## Provenance and known limitations

* **Firmware binaries were not archived**; the firmware source and the planner/bridges are not published (see above).
* **Follower gain Kp = 0.30** for all five experiments. The gain is a constant in the firmware source; during
  development it was set by `sed` in the runner scripts. Evidence: the speed-sweep runner wrote 0.30 and rebuilt
  immediately before the runs (2026-06-05); the source file was last written on 2026-06-05 21:26 with 0.30 and
  not changed afterwards, i.e. before Experiments 1, 4 and 5 (2026-06-08 to 06-14) and during the second half of
  Experiment 3; every runner executed in this period that touched the gain wrote 0.30. Because the binaries and
  build logs were not kept, this is strong circumstantial evidence rather than a binary-level proof. The gain is
  recorded in `run_metadata.json` only for Exp. 4/5.
* **Planner version** (relevant for the copy provided on request). The planner provided is its latest version.
  After the experiments it gained code for a later study (adaptive slot reshaping, environment variables
  `ADAPTIVE_ENABLE`, `ADAPTIVE_SHADOW`), which is inactive unless those variables are set; with the default
  settings it behaves as in the experiments. Experiments 2 and 3 (2026-06-05) predate the logging and
  disturbance-injection features (all off by default).
* **Bridge version.** The bridges were last modified on 2026-06-14 to read the follower mode from
  `python_ws/follow_mode.txt` (default 40) for Experiment 5. Experiments 1–4 ran with the earlier version that
  always requested mode 40; the runners write `follow_mode.txt = 40` for these experiments.
* **Modified/added analysis files** (all other analysis scripts are byte-identical to the originals):
  `run_analysis.sh` and `make_vcrit_points.py` (new); `analyze_vcrit_censored.py` (optional CSV input argument
  added; without an argument it uses its original hard-coded values); `plot_robustness.py` and `plot_vcrit.py`
  (v1.1: axis/legend labels and legend placement only). Comments in the unmodified scripts may refer to table
  numbers of an earlier manuscript.
* **Release changes to the runners**: absolute paths → `common.sh`; `FRESH`/`rm -rf` removed; gain `sed` +
  rebuild replaced by the firmware check; defaults set to the paper configuration; analysis calls at the end
  removed. An earlier 8-trial ablation harness (`production_run.sh`), not used in the paper, is not included.

## Changelog

* **v1.1** — Figure labels updated to match the revised article (`plot_robustness.py`: condition names and
  axis labels; `plot_vcrit.py`: feasibility-map legend moved above the plot); README updated to the article's
  figure/table numbering and title. Apart from these labels, all numerical and table outputs are identical to v1.0.
* **v1.0** — Initial release.

## Citation

If you use this code or data, please cite:

> Takashi Arai, Shiho Oshiro. "Safety-Margin Robustness of an Underwater Leader–Follower Formation under
> Positioning Noise, Latency, and Dropout in Multi-ArduSub SITL."
> Submitted to *Advanced Robotics*.

```bibtex
@unpublished{arai_oshiro_formation_robustness,
  author = {Arai, Takashi and Oshiro, Shiho},
  title  = {Safety-Margin Robustness of an Underwater Leader--Follower Formation under Positioning Noise,
            Latency, and Dropout in Multi-ArduSub {SITL}},
  note   = {Submitted to Advanced Robotics},
}
```

## License

* **Code** (`analysis/`, `scripts/`): MIT License — see [`LICENSE`](LICENSE).
* **Data** (`data/`): Creative Commons Attribution 4.0 International (CC BY 4.0) — see [`data/LICENSE`](data/LICENSE).

Copyright (c) 2026 Takashi Arai and Shiho Oshiro.
