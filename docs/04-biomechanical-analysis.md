# Part 4: Biomechanical Analysis

> ⚠️ **Most `scripts/*.py` files in this section won't run on their own yet.** They're thin entry points that `import` from a `src/` package (e.g. `from analysis.mesh_editor import run_mesh_editor`, `from utils.config_manager import ConfigManager`, `from core.clustering import ...`). Only two implementation modules have been added so far — `src/analysis/mesh_editor.py` and `src/analysis/cluster_mesh_export.py` — and even those import from `src/core/clustering.py` and `src/utils/clustering_state_utils.py`, which haven't been provided. If you have these `src/` files, send them and they'll be added; until then, treat the `scripts/` files as documentation of *intended* behavior rather than runnable code.

## 4.1 Prepare Point Cloud Data

1. Navigate to `vessel-stress-analysis\data\raw\` and create a new folder named after your experiment.
2. Copy `points_colored.npy` from your 4DGS output folder:

   ```
   4DGaussians\output\[experiment_name]\points_colored.npy
   ```

   And paste it into:

   ```
   vessel-stress-analysis\data\raw\[experiment_name]\
   ```

3. Open `run_raw_points_interactive.py` and set `DATA_FILE` to your file path, then run:

   ```bash
   python run_raw_points_interactive.py
   ```

   Inspect the point cloud to confirm the raw data looks correct before proceeding.

## 4.2 Configure Analysis

Navigate to `vessel-stress-analysis/configs/experiments/` and create a new `.json` file named after your experiment. Copy the contents of any existing config file such as `a1.json` as a template and update the following fields, replacing every instance of the example experiment name with your own:

```json
{
  "experiment": {
    "name": "[experiment_name]",
    "description": "[experiment_name]",
    "data_path": "data/raw/[experiment_name]/points_colored.npy",
    "output_dir": "data/processed/[experiment_name]",
    "total_time": 4.0,
    "plots_dir": "data/processed/[experiment_name]/plots"
  }
}
```

> 💡 Set `total_time` to the duration in seconds of the trimmed video.

## 4.3 Interactive Mesh Editing

Run the mesh editor:

```bash
python scripts/run_mesh_editor.py
```

When prompted, select your experiment's `.json` config file.

### Interactive Controls

| Key / Action | Function |
|---|---|
| **Left Click** | Select or deselect a single cluster point |
| **R** | Rectangle Select — drag a box to select multiple points at once |
| **X** | Plane Slice — defines a selection plane based on your current camera view; all edges/points crossing the plane are highlighted in cyan |
| **D** | Delete — permanently removes all selected (magenta/cyan) points and edges for this session |
| **C** | Clear — deselects everything without deleting |
| **S** | Save — saves the clustering state to `data/processed/[experiment_name]/clustering_state_[experiment_name].json` |
| **N** | New Version — saves a versioned state file with a timestamp, preventing overwrites |
| **Spacebar** | Camera Debug — prints current camera coordinates to the terminal |

Use the interactive window to remove floating clusters, spurious edges, and background artifacts while preserving the vessel structure. Rotate to inspect from all angles before saving.

> ⚠️ Press **S** to save before closing. All downstream analysis scripts require `clustering_state_[experiment_name].json` to exist — they will fail if this file is missing.

## 4.4 Stress Analysis

### Step 1: Export Cluster Mesh

Before running stress analysis, pre-calculate cluster movement across all time frames by running:

```bash
python scripts/run_cluster_mesh_export.py
```

This is highly recommended as it significantly speeds up all subsequent physics analysis.

### Step 2: Run Stress Analysis

Open `scripts/run_stress_analysis.py` and set the `EXPERIMENT_QUEUE` list with your experiment config path:

```python
EXPERIMENT_QUEUE = ["configs/experiments/[experiment_name].json"]
```

Then run:

```bash
python scripts/run_stress_analysis.py
```

Output files will be saved to `data/processed/[experiment_name]/`.

## 4.5 Additional Analysis Scripts

The `vessel-stress-analysis` environment contains 35 scripts designed to move data from raw point clouds into publication-quality statistics. Below is a breakdown by use case.

### 1. The Core Pipeline (Must-Run)

These scripts form the backbone of your analysis. Run them in this order for every experiment:

| Script | Description |
|---|---|
| `run_mesh_editor.py` | Start here. Manually delete noise points and save the Clustering State (the ground-truth geometry). See [4.3](#43-interactive-mesh-editing) for full instructions. |
| `run_mesh_editor_debug.py` | A near-identical twin of `run_mesh_editor.py` — same interface, but imports `analysis.mesh_editor_debug` instead of `analysis.mesh_editor`. Presumably a debug/development build of the mesh editor with extra logging or experimental features; use `run_mesh_editor.py` for normal work unless you specifically need whatever the debug variant adds. |
| `run_stress_analysis.py` | The primary engine. Calculates tension/compression over time and generates the first set of average stress plots. See [4.4](#44-stress-analysis) for full instructions. |
| `run_stress_interactive.py` | The stress-side counterpart to `run_displacements_interactive.py` below — a 3D viewer for inspecting stress on the mesh frame-by-frame for a single configured experiment (`EXPERIMENT_CONFIG`), rather than running the full batch analysis. |

### 2. Displacement & Motion Tracking

Use these to understand how much the vessel is physically moving:

| Script | Description |
|---|---|
| `run_displacements_analysis.py` | Processes the entire vessel automatically across a queue of experiment configs (or interactively if `EXPERIMENT_QUEUE` is empty). Best for generating heatmap movies of movement. Note the trailing **s** in the filename — distinct from `run_displacement_analysis.py` below. |
| `run_displacement_analysis.py` | Interactive. Click specific points (e.g., a bifurcation) to track their movement and generate a graph of that region's behavior. |
| `run_displacements_interactive.py` | A 3D viewer to inspect the vector fields of movement frame-by-frame. |

### 3. Anatomical & Regional Analysis

Use these to analyze specific parts of the vessel (e.g., just the cervical section):

| Script | Description |
|---|---|
| `run_stress_analysis_region.py` | Draw a box around a part of the vessel using rectangle selection; calculates average stress for edges connected to vertices in that region. |
| `calculate_max_stresses_regions.py` | Reads the `.npy` files produced by `run_stress_analysis_region.py` (in each experiment's `stress_region_analysis` folder) and extracts the maximum average stress per region into a summary CSV. |
| `calculate_max_displacement_regions.py` | The displacement-side counterpart — reads region-specific displacement `.npy` files and calculates max average displacement per region. |

### 4. Statistical & Comparative Tools

Use these when you have multiple experiments and want to find scientific significance:

| Script | Description |
|---|---|
| `compare_stress_region_conditions.py` | Performs separate one-way ANOVAs (plus pairwise t-tests) for each anatomical location, comparing the three experimental conditions — **Cervical, Terminal, Cavernous**. Reads from `data/processed/max_region_analysis/max_stresses_regions_pivot_scaled.csv`. |
| `compare_stress_conditions.py` | ✏️ Correction: this script **does** exist (an earlier note in this doc incorrectly said it didn't). It's a different, standalone tool from `compare_stress_region_conditions.py` above — rather than reading per-region CSVs, it runs the same ANOVA/Levene/Shapiro-Wilk/pairwise-t-test/Cohen's-d battery on a single **hardcoded** set of six max-stress values per condition (edit the `cervical`/`terminal`/`cavernous` arrays at the bottom of the file directly), and produces a 6-panel summary figure (box plot, violin plot, bar chart, histogram overlay, KDE, and a stats table) saved to `statistical_plots/vessel_condition_comparison.{png,svg}`. Likely an earlier, simpler version that predates the region-based pivot-CSV workflow. |
| `compare_displacement_conditions.py` | Same statistical approach (per-location one-way ANOVA across Cervical/Terminal/Cavernous) for displacement magnitude. Reads from `data/processed/max_region_analysis/max_displacements_regions_pivot.csv`. |
| `calculate_max_displacement_regions.py` | Reads the `.npy` files produced by region-specific displacement analysis and calculates the maximum average displacement per region per experiment — this is what generates the pivot CSV that `compare_displacement_conditions.py` consumes. |
| `calculate_max_stresses.py` | The whole-vessel counterpart to `calculate_max_stresses_regions.py` — reads from each experiment's **`stress_analysis/`** folder (the output of `run_stress_analysis.py`, not the region-specific variant) and reports the maximum average stress per experiment. Supports `--experiments a1 a2 a3`, `--all`, or interactive prompting via argparse. |
| `run_force_analysis.py` | Thin entry point that loads the experiment config and runs `analysis.force_analysis_debug.run_force_analysis`. |
| `test_point_registration.py` | Different purpose than the manual originally implied (a per-experiment frame-tracking diagnostic). The real script rigidly aligns **two different experiments'** exported cluster point clouds to each other using ICP (Iterative Closest Point) on frame 0, then applies that transform across the whole sequence and opens an interactive PyVista viewer (reference in blue, aligned condition in orange, frame slider + left/right arrow keys) so you can visually check how well two conditions' vessel geometries line up. Run as `python scripts/test_point_registration.py [reference_path] [condition_path]`, defaulting to two hardcoded experiment paths if no arguments are given. |
| `compare_point_clouds_interactive.py` | Similar ICP-style two-experiment comparison viewer to `test_point_registration.py`, but **without** the rigid alignment step — shows the two point clouds in their original coordinate spaces and optionally computes frame-by-frame Chamfer distance between them (`SKIP_DISTANCE_ANALYSIS = True` by default for faster loading). Use this to see raw positional difference; use `test_point_registration.py` when you want the geometries pre-aligned for shape-only comparison. |
| `binary_map.py` | A third point-cloud comparison tool, this one stress-aware: ICP-aligns a condition experiment's per-vertex stress timeseries (from `export_vertex_stress_timeseries.py`, see below) onto a reference experiment's geometry, then renders an RGB "mixture map" — reference stress in red, condition stress in blue, overlap in purple — either as a single time-summarized view (mean or max over time) or a per-frame slider view (`PER_FRAME_VIEW = True`). |
| `ternary_map.py` | Three-condition extension of `binary_map.py` — ICP-aligns **three** conditions' (default: Cervical, Cavernous, Terminal) per-vertex stress timeseries onto one reference experiment's geometry and renders them as a 3-channel RGB mixture (e.g. R=Cervical, G=Cavernous, B=Terminal), so overlapping high-stress regions across all three conditions appear as blended colors rather than a single red/blue split. Configure `REFERENCE_EXPERIMENT_FILE` and the `CONDITION_FILES` dict at the top of the file. |

### 5. Publication & Data Export

Use these to turn results into final figures for a paper or report:

| Script | Description |
|---|---|
| `make_max_stress_bar_graph_paper.py` | Creates a publication-quality bar graph comparing max mean/median stresses between two conditions, using region data from `run_stress_analysis_region.py`. |
| `make_max_displacement_bar_graph_paper.py` | The current version for displacement — compares max mean/median displacement across configured conditions and anatomical regions (e.g. M1 Convex, M1/M2 Bifurcation, M2 Inferior Branch), reading from each config's `displacement_region_analysis` output folder. |
| `make_max_displacement_and_stress_two_panel.py` | Combines the displacement and stress bar graphs above into one **two-panel figure** (Panel A = displacement, Panel B = stress), with panel labels, for journal submission where a single combined figure is preferred over two separate ones. Produces both mean and median versions, same as the individual scripts. |
| `make_max_mean_displacement_bar_graph.py` | ⚠️ An earlier, superseded version of the script above — fewer regions, mean-only output, and reads from a differently-named `displacement_analysis` output folder. Kept for reference; prefer `make_max_displacement_bar_graph_paper.py` for new figures. |
| `make_displacement_analysis_graph.py` | ⚠️ Singular — distinct from `make_displacement_analysis_graphs.py` (plural) below. Generates a single publication-quality plot for **one** experiment (the one currently selected via `ConfigManager()`), reading that experiment's own `tracked_displacements_mm.npy`/`tracked_indices.npy`, and prompts interactively for a custom plot title. |
| `make_displacement_analysis_graphs.py` | Reads multiple saved `tracked_displacements_mm.npy` / `tracked_indices.npy` files (from interactive point tracking) and overlays them as multiple lines on one publication-quality graph. |
| `export_vertex_stress_timeseries.py` | Converts the edge-based stresses from `run_cluster_mesh_export.py`'s output into **per-vertex** stress timeseries (mean or max aggregation across each vertex's connected edges), saved as `vertex_stress_timeseries_{exp}.npy`. This is what `binary_map.py` (above) consumes for its red/blue stress mixture visualization. Defaults to processing experiments a5–a18. |
| `convert_numpy_to_csv.py` | The generic version the manual originally described — aggregates **both** stress (from `stress_region_analysis/`) and displacement (checking `displacement_analysis/`, `displacements_analysis/`, and `displacement_region_analysis/` folder names) for experiments a1–a18 into two combined CSVs: `averaged_stresses_regions.csv` and `averaged_displacements_regions.csv`. |
| `convert_numpy_to_csv_strain.py` | A narrower, stress-only variant of the script above. Reads each experiment's `stress_region_analysis/*.npy` files, converts stress → strain (`strain = stress / young_modulus_silicone`, with an optional `1.15/25.5` scale factor applied by default), and writes one combined `averaged_strains_regions[_scaled].csv` across all experiments. |
| `generate_plots.py` | Reads the combined CSVs produced by `convert_numpy_to_csv.py` (`averaged_stresses_regions_scaled.csv` and `averaged_displacements_regions.csv`) and generates one individual time-series PNG per experiment per region (stress in red, displacement in blue), saved to `data/processed/analysis_results/`. Contains a `REGION_MAP` dict for normalizing inconsistent region-name spellings/typos across experiments (e.g. `m1_conex` → `M1 Convex`) — extend this if you encounter new naming variants. |
| `zip_mesh_exports.py` | Different file type than the manual described (`.obj`/`.vtk`). Bundles the `.npy` cluster-mesh export files produced by `run_cluster_mesh_export.py` (`cluster_export_*.npy` from each experiment's `cluster_mesh_export/` folder) into a single `mesh_exports_bundle.zip` for sharing with collaborators. Defaults to a hardcoded `EXPERIMENT_QUEUE`; set it to `[]` to instead auto-scan all experiments in `data/processed/`. |

### 6. Utilities & Debugging

| Script | Description |
|---|---|
| `copy_configs.py` | Takes one template experiment config (`TEMPLATE_PATH`) and generates a batch of new config files by substituting a parameter string (e.g. `rgd0.001` → `rgd0.1`, `rgd1`, etc., per `PARAM_GRID`) into both the filename and file contents. Built for hyperparameter sweeps (e.g. varying `lambda_rigid`) rather than general-purpose "copy this config for a new experiment" use — edit `TEMPLATE_PATH`, `PARAM_GRID`, and `OLD_PARAM_STRING` for your own sweep. |
| `grid_search_parameters.py` | Loads a single frame of point-cloud data via a file picker and sweeps clustering hyperparameters — DBSCAN `eps`/`min_samples` (spatial), KMeans cluster count (color), and combinations of color-then-spatial clustering — rendering an off-screen PyVista screenshot of each parameter combination's resulting mesh/deformation so you can visually pick the best settings for noisy data. |
| `remove_old_data.py` | Cleans up disk space by deleting old renders/GIFs in `data/processed/<experiment>/{stress_analysis,displacements_analysis}/`, keeping only the most recent `renders_*` folder and the most recent `renders_*.gif` per experiment. Set `DRY_RUN = True` to preview what would be deleted before actually deleting; `CLEANUP_MODE` controls whether it targets stress, displacements, or both. |
| `get_experiment_bbox.py` | Loads one experiment's clustered point-cloud export (frame 0) and prints/visualizes its physical bounding-box dimensions in mm (converted from internal units via a checkerboard-calibration-derived scale factor), plus volume. Opens a PyVista window showing the cluster centroids, mesh edges, and a wireframe bounding box. Set `EXPERIMENT_NAME` at the top of the file before running. |

> 📝 The manual states this environment has **35 scripts total**; as of this update, **39** have been identified across the repo (`run_mesh_editor.py`, `run_mesh_editor_debug.py`, `run_stress_analysis.py`, `run_stress_interactive.py`, `run_cluster_mesh_export.py`, `run_raw_points_interactive.py`, `run_displacement_analysis.py`, `run_displacements_analysis.py`, `run_displacements_interactive.py`, `run_stress_analysis_region.py`, `run_force_analysis.py`, `calculate_max_stresses.py`, `calculate_max_stresses_regions.py`, `calculate_max_displacement_regions.py`, `compare_stress_conditions.py`, `compare_stress_region_conditions.py`, `compare_displacement_conditions.py`, `compare_point_clouds_interactive.py`, `test_point_registration.py`, `binary_map.py`, `ternary_map.py`, `make_max_stress_bar_graph_paper.py`, `make_max_displacement_bar_graph_paper.py`, `make_max_displacement_and_stress_two_panel.py`, `make_max_mean_displacement_bar_graph.py`, `make_displacement_analysis_graph.py`, `make_displacement_analysis_graphs.py`, `export_vertex_stress_timeseries.py`, `convert_numpy_to_csv.py`, `convert_numpy_to_csv_strain.py`, `generate_plots.py`, `zip_mesh_exports.py`, `copy_configs.py`, `grid_search_parameters.py`, `remove_old_data.py`, `get_experiment_bbox.py`, plus the underlying `src/analysis/mesh_editor.py` and `src/analysis/cluster_mesh_export.py` implementation modules). The manual's "35" count continues to look like an undercount rather than a ceiling — there are likely a few more `src/`-level implementation modules (e.g. `src/core/clustering.py`, `src/utils/config_manager.py`, `src/utils/clustering_state_utils.py`, `src/utils/vessel_utils.py`, `src/utils/rectangle_select_points.py`, `src/analysis/stress_analysis.py`, `src/analysis/stress_interactive.py`, `src/analysis/stress_analysis_region.py`, `src/analysis/force_analysis_debug.py`, `src/analysis/displacement_analysis.py`, `src/analysis/displacements_analysis.py`, `src/analysis/displacements_interactive.py`, `src/analysis/mesh_editor_debug.py`, `src/analysis/raw_points_interactive.py`) that the `scripts/*.py` entry points import but that haven't been sent yet — **these remain the highest-value remaining files**, since each one unlocks multiple already-documented scripts at once rather than adding a new standalone tool. Send them whenever you have them.

---

**Previous:** [Part 3 — 4D Gaussian Splatting Training](03-4dgs-training.md)
**Back to:** [README](../README.md)
