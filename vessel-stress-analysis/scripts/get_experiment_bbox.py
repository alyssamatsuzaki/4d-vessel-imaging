#!/usr/bin/env python3
"""
Calculation of experiment bounding box dimensions in millimeters using clustered data.
The experiment is specified by the EXPERIMENT_NAME constant at the top of the file.
This script uses the exported cluster data for more consistent bounding box calculations.
"""

import numpy as np
import os
import sys
from pathlib import Path

# Add src directory to Python path
script_dir = Path(__file__).parent
project_root = script_dir.parent
src_path = project_root / "src"
sys.path.insert(0, str(src_path))

from utils.config_manager import ConfigManager

# =============================================================================
# CONFIGURATION
# Specify the experiment name here (e.g., "a1", "e4", "1.0mm", etc.)
# This should correspond to a filename in config/experiments/
EXPERIMENT_NAME = "a1"
# =============================================================================

# ── Physical-scale constants (Reference: src/analysis/displacement_analysis.py) ──
CHESS_TOTAL_LENGTH_M    = 6.195 / 100        # length across 8 squares (metres)
CHESS_SQUARES_ALONG_X   = 8              # number of squares measured
CHESS_SQUARE_LENGTH_M   = CHESS_TOTAL_LENGTH_M / CHESS_SQUARES_ALONG_X  # ~0.774375 cm per square
CALIB_SCALING_FACTOR    = 0.667125       # factor used in calibration objp
CORRECTION_FACTOR       = 6.195 / 5.053 # ratio of real-life chessboard length to calculated length
UNIT_TO_MM              = (CHESS_SQUARE_LENGTH_M / CALIB_SCALING_FACTOR) * 1000 * CORRECTION_FACTOR
# ────────────────────────────────────────────────────────────────────────────────

def get_bounding_box_dimensions():
    """
    Calculate and print the bounding box dimensions of the specified experiment in mm.
    Uses clustered data from cluster_mesh_export.
    """
    # 1. Determine config path
    config_file = project_root / "config" / "experiments" / f"{EXPERIMENT_NAME}.json"
    
    if not config_file.exists():
        print(f"Error: Configuration file not found: {config_file}")
        # List available experiments as a hint
        exp_dir = project_root / "config" / "experiments"
        if exp_dir.exists():
            available = [f.stem for f in exp_dir.glob("*.json")]
            print(f"Available experiments: {', '.join(available[:10])}...")
        return

    # 2. Load configuration
    try:
        config_manager = ConfigManager(str(config_file))
        config = config_manager.config
    except Exception as e:
        print(f"Error loading configuration: {e}")
        return

    # 3. Look for clustered data export
    output_dir = config['experiment']['output_dir']
    if not os.path.isabs(output_dir):
        output_dir = project_root / output_dir
    else:
        output_dir = Path(output_dir)
        
    export_dir = output_dir / "cluster_mesh_export"
    possible_filenames = [
        f"cluster_export_{EXPERIMENT_NAME}.npy",
        f"cluster_mesh_timeseries_{EXPERIMENT_NAME}.npy"
    ]
    
    export_path = None
    for filename in possible_filenames:
        path = export_dir / filename
        if path.exists():
            export_path = path
            break
            
    if export_path is None:
        print(f"\n" + "!"*60)
        print("MISSING CLUSTER EXPORT DATA")
        print("!"*60)
        print(f"No clustered data found in: {export_dir}")
        print("Please run the cluster mesh export script first:")
        print(f"\n  python scripts/run_cluster_mesh_export.py")
        print("\n" + "!"*60)
        return

    print(f"Loading clustered data from: {export_path}")
    try:
        # Load exported cluster data (it's a dictionary)
        export_data = np.load(export_path, allow_pickle=True).item()
        
        # We use the initial cluster positions for bounding box (T=0)
        if "initial_cluster_means" in export_data:
            clusters = export_data["initial_cluster_means"]
        elif "cluster_positions" in export_data:
            clusters = export_data["cluster_positions"][0]
        else:
            print("Error: Could not find cluster positions in export data.")
            return
            
        edges = export_data.get("edges", None)
        
    except Exception as e:
        print(f"Error loading export data: {e}")
        return

    # 4. Calculate bounding box from cluster centroids
    min_coords = np.min(clusters, axis=0)
    max_coords = np.max(clusters, axis=0)
    dimensions_raw = max_coords - min_coords
    
    # 5. Convert to millimeters
    dimensions_mm = dimensions_raw * UNIT_TO_MM
    
    # calculation of volume
    volume_mm3 = dimensions_mm[0] * dimensions_mm[1] * dimensions_mm[2]

    # 6. Display results
    print("\n" + "="*60)
    print(f"  CLUSTERED BOUNDING BOX ANALYSIS: {EXPERIMENT_NAME}")
    print("="*60)
    print(f"  Data source: {export_path}")
    print(f"  Number of clusters: {clusters.shape[0]}")
    if edges is not None:
        print(f"  Number of edges: {edges.shape[0]}")
    print(f"  Scaling Factor: {UNIT_TO_MM:.6f} units/mm")
    print("-"*60)
    print(f"  DIMENSIONS (mm):")
    print(f"    Width  (X): {dimensions_mm[0]:.2f} mm")
    print(f"    Height (Y): {dimensions_mm[1]:.2f} mm")
    print(f"    Depth  (Z): {dimensions_mm[2]:.2f} mm")
    print("-"*60)
    print(f"  RAW UNITS (scaling independent):")
    print(f"    X range: [{min_coords[0]:.4f}, {max_coords[0]:.4f}]")
    print(f"    Y range: [{min_coords[1]:.4f}, {max_coords[1]:.4f}]")
    print(f"    Z range: [{min_coords[2]:.4f}, {max_coords[2]:.4f}]")
    print("="*60 + "\n")

    # 7. Visualization
    print("Generating visualization...")
    import pyvista as pv
    
    plotter = pv.Plotter(title=f"Clustered Bounding Box - {EXPERIMENT_NAME}")
    
    # Add clusters
    plotter.add_points(clusters, color='magenta', point_size=10, render_points_as_spheres=True, label="Cluster Centroids")
    
    # Add mesh edges if available
    if edges is not None:
        # Create pyvista lines
        lines = np.hstack([np.full((edges.shape[0], 1), 2), edges])
        edge_mesh = pv.PolyData(clusters, lines=lines)
        plotter.add_mesh(edge_mesh, color='cyan', line_width=2, label="Mesh Edges")
    
    # Add bounding box
    bounds = (min_coords[0], max_coords[0], min_coords[1], max_coords[1], min_coords[2], max_coords[2])
    bbox_mesh = pv.Box(bounds=bounds)
    plotter.add_mesh(bbox_mesh, color='red', style='wireframe', line_width=2, label="Bounding Box")
    
    # Add axes and dimensions labels
    plotter.add_axes()
    
    # Add a legend
    plotter.add_legend()
    
    # Add dimension text
    info_text = (
        f"Experiment: {EXPERIMENT_NAME}\n"
        f"Dimensions (mm):\n"
        f"X: {dimensions_mm[0]:.2f}\n"
        f"Y: {dimensions_mm[1]:.2f}\n"
        f"Z: {dimensions_mm[2]:.2f}"
    )
    plotter.add_text(info_text, position='upper_left', font_size=12, color='white')
    
    # Set camera position if available in config
    camera_pos = config.get('camera', {}).get('position')
    if camera_pos:
        plotter.camera_position = camera_pos
    
    print("Showing plot... (close the window to finish)")
    plotter.show()

if __name__ == "__main__":
    get_bounding_box_dimensions()
