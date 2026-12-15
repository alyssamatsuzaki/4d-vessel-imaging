# Part 2: Preprocessing and NeRF Dataset Creation

## 2.1 Generate Timestamps

Open `Preprocess/config.json` and ensure the following values are correctly set before running:

```json
"video_path": "C:\\Users\\elega\\Videos\\[experiment_name]_trimmed_ds_N.mkv",
```

All other parameters (`timestamps_path`, etc.) are already configured.

Then run:

```bash
python Preprocess/gen_timestamps.py
```

This generates a CSV file of normalized timestamps (0.0 to 1.0) for each frame across all camera views, used to synchronize the cameras during 3D reconstruction.

> **Note:** This step will likely be integrated into `create_nerf_data_full.py` in a future update to streamline the pipeline.

## 2.2 Split Video into Individual Camera Views

Activate the SAM2 environment:

```bash
conda activate sam2
```

> ⚠️ **This script works differently than originally documented.** The actual `split_videos.py` does not read from a `VIDEO_PATHS` list — see corrected instructions below.

Open `split_videos.py` and update the following near the top of the file:

```python
# Define which cameras to save (0 = don't save, 1 = save)
CAMERA_SAVE_FLAGS = [1, 0, 0, 0, 0, 0, 0, 0, 0]  # e.g. save only camera 1, skip the rest

# Path to the input video
video_path = r"C:\Users\EMC 1\Documents\GitHub\3D-vessel-imaging\OBS Videos\2024-09-10 17-15-32.mkv"
```

- `CAMERA_SAVE_FLAGS` is a list with one entry per camera (currently sized for 9 — see the [camera count discrepancy note](../README.md#known-limitations--planned-improvements)); set an entry to `1` to extract that camera, `0` to skip it.
- `video_path` should point at your downsampled multi-camera grid video (e.g. `[experiment_name]_trimmed_ds_N.mkv`).

Then run:

```bash
python split_videos.py
```

This reads `grid_rows`, `grid_cols`, and `num_cams` from `Preprocess/config.json`, splits the multi-camera grid video into individual per-camera videos using FFmpeg (lossless FFV1 codec), and saves them as `camera_{n}.mkv` inside a folder named `OBS Videos/<source_video_filename>_split/`.

## 2.3 SAM2 Video Segmentation

> ⚠️ **This script works differently than originally documented.** It's a PyQt6 desktop app (`mask_videos.py`, not `mask_videos_fastest.py`) that lets you step through cameras within a single grid video, rather than opening separate per-camera video files one at a time.

Run the masking tool:

```bash
python mask_videos.py
```

> 📝 This script is marked `# Currently still WIP` at the top of the source file. It expects SAM2 checkpoint files at `checkpoints/sam2.1_hiera_base_plus.pt` with config `configs/sam2.1/sam2.1_hiera_b+.yaml` (relative paths, set near the top of `init_sam2()`), and runs on CUDA (`device="cuda"`) — update these if your SAM2 checkpoint location or device differs. It also loads `Preprocess/config.json` via a **hardcoded absolute path** (`C:\Users\elega\Documents\GitHub\3D-vessel-imaging\Preprocess\config.json`) — if your clone lives elsewhere, update `load_config()` or the script will silently fall back to a 1×1 grid default.

This launches a window titled "SAM2 Video Segmentation App - Camera by Camera Mode." It reads `grid_rows`, `grid_cols`, `view_width`, and `view_height` from `Preprocess/config.json` to know how to crop each camera's view out of the grid.

### Step 1: Load the Video

Click **Select Video** and choose your multi-camera grid video (the same split/downsampled video, not a pre-split per-camera file — this tool crops camera views internally). Wait for it to fully load; this can take a while since it extracts every frame.

### Step 2: Navigate to a Camera

Use **Previous Camera** / **Next Camera** to step through camera views one at a time. The current camera number is shown in the indicator (e.g. "Camera: 1/9").

### Step 3: Annotate the Region of Interest

- `Ctrl + scroll wheel` zooms in/out
- Click **Add Points**, then:
  - **Left-click** adds a positive point (region to keep — the vessel)
  - **Right-click** adds a negative point (region to exclude — background and apparatus)
- Use **Remove Points** (drag a box) or **Remove All Points** to undo annotations on the current frame; **Undo** (or Ctrl+Z) reverts the last point action.

### Step 4: Propagate the Mask

Click **Propagate** to track the mask through all frames **for the currently selected camera only**. The button reads "Propagating" while running and re-enables controls when finished. Review the result using the frame slider, **Previous/Next Frame**, or **Previous/Next Key Frame** (jumps to frames where you placed points).

If propagation is poor or inconsistent, click **Restart Propagation** — this clears all points and masks for the *current camera only* (other cameras' work is preserved) and resets you to frame 0 to re-annotate.

### Step 5: Repeat for Each Camera

Move to the next camera with **Next Camera** and repeat Steps 3–4. Masks are tracked per-camera internally, so you don't need to save between cameras.

### Step 6: Save the Masked Video

Once all cameras you care about are masked, click **Save Masked Video**. This reconstructs the full multi-camera grid frame-by-frame — using each camera's mask where available, and black for any camera with no mask — and prompts you for a save location. It will save as `.mkv`/`.avi` (lossless FFV1) or `.mp4`/`.avi` (compressed H.264) depending on the `DO_LOSSLESS` flag near the top of the script.

> ⚠️ This produces one merged, masked grid video directly — you do not need a separate "merge" step for masking. See the note in [2.4](#24-merge-masked-videos) below.

## 2.4 Merge Masked Videos

> ⚠️ **This script's workflow differs from the original manual.** If you used `mask_videos.py` above and clicked **Save Masked Video**, you already have your merged, masked grid video — you can skip this section entirely. `merge_videos.py` is useful if your masked camera videos exist as **separate per-camera files** (e.g. `camera_0_masked.mkv`, `camera_1_masked.mkv`, ...) that need to be stitched into a single grid video.

If you do have separate per-camera masked files, run:

```bash
python merge_videos.py
```

> 📝 Like `mask_videos.py`, this script loads `Preprocess/config.json` via a **hardcoded absolute path** (`C:\Users\elega\Documents\GitHub\3D-vessel-imaging\Preprocess\config.json`). Update the `config_path` variable near the top of the script if your clone lives elsewhere.

This will:

1. Read `grid_rows` / `grid_cols` from `Preprocess/config.json`
2. Open a folder picker dialog — select the folder containing your `camera_{n}_masked.mkv` files
3. Fill in black video for any missing camera file
4. Stitch all camera videos into a single grid video using FFmpeg, saved as `stitched_output.mkv` inside the selected folder

The `DO_LOSSLESS` flag near the top of the script controls output quality (`True` = lossless H.264 at qp 0, `False` = compressed H.264 at crf 18, saved as `.mp4`).

> ⚠️ Open the output video and scrub through the full timeline to confirm that all camera views are correctly masked from start to finish. If any camera has inconsistent or missing masking, return to [Section 2.3](#23-sam2-video-segmentation) and redo the masking for that camera before re-running this script.

## 2.5 Create NeRF Dataset

Switch back to the 4D vessel imaging environment (conda environment name `3D-vessel-imaging`, kept as-is unless you rename it yourself):

```bash
conda activate 3D-vessel-imaging
```

Then run:

```bash
python Preprocess/create_nerf_data_full.py
```

> 📝 The actual output path differs from a fixed `NeRF Data\` folder: the script auto-generates a timestamped subfolder, `NeRF Data/vessel-YYYY-MM-DD_HH-MM-SS/`, relative to wherever you run the command from (so run it from the `3D-vessel-imaging` repo root). It also has a `MAKE_TEST = False` flag near the top of the script — by default it only generates `train/` data and skips the `test/` set entirely (it would otherwise pick `TEST_CAMERAS` random cameras and write `test/` + `transforms_test.json`). Set `MAKE_TEST = True` if you need a test split generated automatically; otherwise see [Part 3.1](03-4dgs-training.md#31-prepare-dataset) for copying `test/` from an existing experiment instead.

Output will be saved to `NeRF Data/vessel-<timestamp>/` and will contain:

- `train/` folder — extracted and calibrated frames for all cameras
- `transforms_train.json` — camera transform matrices and timestamps for training

Verify that both the `train/` folder and `transforms_train.json` are present and that the image count matches the expected number of frames × number of cameras before proceeding to 4DGS training.

> 📝 With a calibration from `calibrate_cameras.py` (Section 1.3), each frame is resampled into a square-pixel camera that matches its `transform_matrix`, and `camera_angle_x` is taken from `camera_parameters.json`, so the script prints `Using camera_angle_x = ...` if the two differ. Images are always `nerf_image_size` square (1200 px). Areas outside a camera's real view come out black and become transparent, like masked background. A `test/` folder copied from an older experiment (Part 3.1) was made with that experiment's calibration, so its evaluation numbers do not describe the new rig; training is unaffected.

---

**Previous:** [Part 1 — OBS Camera Setup and Recording](01-camera-setup-and-recording.md)
**Next:** [Part 3 — 4D Gaussian Splatting Training](03-4dgs-training.md)
