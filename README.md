# 4D Vessel Imaging

Pipeline for capturing, reconstructing, and biomechanically analyzing 3D vessel deformation using a multi-camera array (8 cameras per the instruction manual; see camera count note below), 4D Gaussian Splatting (4DGS), and point-cloud stress analysis.

## Pipeline Overview

```
1. OBS Camera Setup & Recording   →  raw multi-camera video + calibration
2. Preprocessing & NeRF Dataset   →  masked, synchronized per-camera frames
3. 4D Gaussian Splatting Training →  4D point cloud (points_colored.npy)
4. Biomechanical Analysis         →  stress/displacement results & figures
```

## Documentation

| Section | Description |
|---|---|
| [Part 1 — OBS Camera Setup and Recording](docs/01-camera-setup-and-recording.md) | Hardware connection, OBS scene setup, checkerboard calibration, sample video recording, trimming/downsampling |
| [Part 2 — Preprocessing and NeRF Dataset Creation](docs/02-preprocessing-and-nerf-dataset.md) | Timestamp generation, video splitting, SAM2 segmentation, mask merging, NeRF dataset export |
| [Part 3 — 4D Gaussian Splatting Training](docs/03-4dgs-training.md) | Dataset prep, training, point cloud export |
| [Part 4 — Biomechanical Analysis](docs/04-biomechanical-analysis.md) | Point cloud prep, mesh editing, stress/displacement analysis, full script reference |

## Hardware

- 8× Arducam IMX586 48MP Motorized Focus USB 3.0 (model B0478)
- Checkerboard calibration target (raised ~1" on level supports)
- LED lighting (calibration) + UV lamp (sample recording)
- Linear actuator (10 cm), Arduino UNO, L298N motor controller, dual-potentiometer breadboard — see [Linear Actuator Use Guide](docs/linear-actuator-use-guide.md)
- 3070Ti GPU (or equivalent) for 4DGS training

## Software Environments

This project uses two conda environments:

- `3D-vessel-imaging` — main preprocessing, calibration, and NeRF dataset pipeline (conda environment name, kept as-is — rename it on your machine too if you want it to match the repo)
- `sam2` — SAM2-based video segmentation (Part 2.3)

```bash
conda activate 3D-vessel-imaging
# or
conda activate sam2
```

## Repository Structure

```
4D-vessel-imaging/
├── arduino/
│   ├── PotControlledMove/
│   │   └── PotControlledMove.ino
│   └── FixedDistanceMove/
│       └── FixedDistanceMove.ino
├── Preprocess/
│   ├── config.json
│   ├── calibrate_cameras.py          # automated calibration (Part 1.3)
│   ├── create_calibration_images.py
│   ├── gen_calib_data_images.py
│   ├── gen_timestamps.py
│   ├── create_nerf_data_full.py
│   ├── Camera Calibration/
│   │   └── calibrations/
│   │       └── calibration_images/
│   └── Timestamping/
│       └── timestamps.csv
├── trim_video.py
├── count_video_frames.py
├── downsample_videos.py
├── split_videos.py
├── mask_videos.py
├── merge_videos.py
└── NeRF Data/
    ├── train/
    └── transforms_train.json

4DGaussians/
├── content/[experiment_name]/
│   ├── train/
│   ├── test/
│   ├── transforms_train.json
│   └── transforms_test.json
├── train_queue.py
├── export_numpy_queue.py
└── output/[experiment_name]/

vessel-stress-analysis/
├── data/
│   ├── raw/[experiment_name]/
│   └── processed/[experiment_name]/
├── configs/experiments/[experiment_name].json
├── run_raw_points_interactive.py
├── src/
│   └── analysis/
│       ├── mesh_editor.py
│       └── cluster_mesh_export.py
│       └── ... (core/, utils/, and other analysis/ modules not yet provided — see Part 4 note)
└── scripts/
    ├── run_mesh_editor.py
    ├── run_mesh_editor_debug.py
    ├── run_stress_analysis.py
    ├── run_stress_interactive.py
    ├── run_cluster_mesh_export.py
    ├── run_displacement_analysis.py
    ├── run_displacements_analysis.py
    ├── run_displacements_interactive.py
    ├── run_stress_analysis_region.py
    ├── run_force_analysis.py
    ├── calculate_max_stresses.py
    ├── calculate_max_stresses_regions.py
    ├── calculate_max_displacement_regions.py
    ├── compare_stress_conditions.py
    ├── compare_stress_region_conditions.py
    ├── compare_displacement_conditions.py
    ├── compare_point_clouds_interactive.py
    ├── test_point_registration.py
    ├── binary_map.py
    ├── ternary_map.py
    ├── make_max_stress_bar_graph_paper.py
    ├── make_max_displacement_bar_graph_paper.py
    ├── make_max_displacement_and_stress_two_panel.py
    ├── make_max_mean_displacement_bar_graph.py
    ├── make_displacement_analysis_graph.py
    ├── make_displacement_analysis_graphs.py
    ├── export_vertex_stress_timeseries.py
    ├── convert_numpy_to_csv.py
    ├── convert_numpy_to_csv_strain.py
    ├── generate_plots.py
    ├── grid_search_parameters.py
    ├── copy_configs.py
    ├── zip_mesh_exports.py
    ├── remove_old_data.py
    ├── get_experiment_bbox.py
    └── ... (see Part 4 script reference for scripts not yet provided)
```

## Quick Start (New Experiment Checklist)

1. Record and process calibration video — [Part 1.2–1.3](docs/01-camera-setup-and-recording.md)
2. Record, trim, and downsample sample video — [Part 1.4](docs/01-camera-setup-and-recording.md)
3. Generate timestamps, segment, and build NeRF dataset — [Part 2](docs/02-preprocessing-and-nerf-dataset.md)
4. Train 4DGS and export point cloud — [Part 3](docs/03-4dgs-training.md)
5. Edit mesh and run stress/displacement analysis — [Part 4](docs/04-biomechanical-analysis.md)

## Known Limitations / Planned Improvements

- **Camera count discrepancy:** the instruction manual describes an 8-camera setup (4080×4080 grid, 1360×1360 per view), but the actual `Preprocess/config.json` in this repo is configured for **9 cameras** in a 3×3 grid (`num_cams: 9`, `cam_width: 3180`, `cam_height: 2160`, view 1360×1360). If you're running with 8 physical cameras, double check `config.json` and the flip arrays in `gen_calib_data_images.py` (currently sized for 8 entries) before calibrating — these will need a 9th entry/the 9-camera grid math reconciled, or `config.json` corrected back to 8 if the 9th slot is intentionally left blank/unused.
- Checkerboard orientation currently requires manual flip-array correction per camera; a future update may use an ArUco/ChArUco board to determine absolute configuration automatically (see [Part 1.3](docs/01-camera-setup-and-recording.md)).
- Timestamp generation (`gen_timestamps.py`) is a separate step that may be folded into `create_nerf_data_full.py` in a future update (see [Part 2.1](docs/02-preprocessing-and-nerf-dataset.md)).
- **Calibration image path mismatch:** `create_calibration_images.py` saves images to `Preprocess/calibrations/` (relative to the script's own directory), but `gen_calib_data_images.py` reads from `Preprocess/Camera Calibration/calibrations/` — a different folder entirely (note the extra `Camera Calibration` segment). Neither actually uses the manual-described `.../calibrations/calibration_images/` subfolder. Before running calibration, either move the saved images to match `IMAGES_PATH` in `gen_calib_data_images.py`, or edit one of the two scripts so their paths agree.
- `split_videos.py`, `mask_videos.py`, and `merge_videos.py` in this repo work differently than the step-by-step manual describes — see the note at the top of [Part 2 — Preprocessing and NeRF Dataset Creation](docs/02-preprocessing-and-nerf-dataset.md) for the corrected instructions matching the actual scripts.
# 4D-vessel-imaging
