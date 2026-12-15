# Part 1: OBS Camera Setup and Recording

## 1.1 Initial Camera Setup

### Step 1: Connect Hardware

1. Connect all 8 Arducam cameras using USB-A to USB-C cables, connecting the USB-C port on each camera to a USB-A port on your computer.
   - Camera model: Arducam IMX586 48MP Motorized Focus USB 3.0 (B0478)
2. Verify camera recognition:
   - Press `Win + X` and select **Device Manager**, or search "Device Manager" in the Windows search bar
   - Expand **Cameras**
   - Verify all 8 cameras are listed as `Arducam B0478 USB3 48MP`

## 1.2 Recording Calibration Video

### Step 1: Open OBS and Load the Camera Scene

Open OBS Studio and select the **"Camera"** scene from the Scene Collections dropdown. This scene is already configured — you can skip to Step 2.

If you need to recreate the scene (e.g., for troubleshooting):

- Create a new scene in Scene Collections
- Add 8 video capture sources, named `c1, c2, ... c8` (exact naming doesn't matter), assigning one camera per source
- Set each camera to a 2160p setting, and crop each one down to 1360×1360 by applying **Edit Transform**
- This produces a full scene of 4080×4080 px in a 3×3 grid. Manually input positions to place each view correctly in the grid
- Add a single "squares" image source — a green dot that marks the center of the canvas, used to help center the checkerboard during setup

### Step 2: Verify All Camera Feeds Are Live

- Deactivate and reactivate each camera source to confirm all 8 cameras are displaying live footage
- As an additional check, switch to a different scene collection and switch back to "Camera" — this forces a refresh and confirms all feeds are active
- You may also check all cameras are active by turning on and off the lights to see if the changes reflect in all cameras

### Step 3: Set Up the Checkerboard

1. Place the checkerboard on a raised platform (approximately 1 inch high), supported by screws of equal height to keep it level and flat
2. Remove any covers from the capture area
3. Turn on LED lighting — ensure even illumination with no glare or reflections on the checkerboard
4. Position the checkerboard so that:
   - The entire checkerboard is fully visible in all 8 camera views with no cropped edges
   - The green dot is centered on the checkerboard in each view
   - Adjust camera positions as needed to achieve this

### Step 4: Adjust Camera Focus

In OBS, go to **Properties → Configure Video → Camera Control → Focus** for each camera and adjust until the image is as sharp as possible.

> Calibration is highly sensitive to checkerboard edge clarity — blurry edges will cause corner detection to fail.

Tip: You may adjust the preview size in OBS by holding `Space` and scrolling with the mouse wheel to get a better view of each camera view.

### Step 5: Record

Once all cameras are live, in focus, and the checkerboard is correctly framed:

1. Click **Start Recording** in OBS
2. Record for at least one frame
3. Click **Stop Recording**
4. Note the output file location for use in the next step

> 💡 Record two or three seconds rather than a single frame and keep the board still: the calibration averages the first five frames to reduce noise. The green "squares" source can be on or off for the calibration recording; `calibrate_cameras.py` handles both. Leaving it on makes centring the board easier.

## 1.3 Camera Calibration Processing

Calibration is one command. It replaces the old three-script routine (`create_calibration_images.py`, `gen_calib_data_images.py`, and hand-editing the flip arrays), which is kept below as a fallback.

### Step 1: Set Up the Environment

Open a terminal, navigate to the 4D vessel imaging repository (the folder on disk may still be named `3D-vessel-imaging`), and activate the environment:

```bash
cd C:\Users\elega\Documents\GitHub\3D-vessel-imaging
conda activate 3D-vessel-imaging
```

### Step 2: Configure Settings

Open `Preprocess/config.json` and check:

- `calibration_video_path`: the video recorded in [Section 1.2](#12-recording-calibration-video). You can also pass it on the command line with `--video`.
- `num_cams`: the number of live cameras in the OBS grid (9 for the experimental rig). Cameras are numbered left to right, top to bottom in the 3×3 grid.
- `calibration.expected_cameras_below_board`: set this to how many cameras sit below the board (for example `4`). The script then fails loudly if a camera is solved on the wrong side, which is the symptom of a mis-numbered board. Leave it `null` to skip the check.

The other new keys rarely change:

| Key | Default | Meaning |
|---|---|---|
| `camera_angle_x` | `0.418` | Field of view (radians) of the images handed to 4DGS. Written into `transforms_train.json`. |
| `nerf_image_size` | `1200` | Side length (px) of those images. |
| `checkerboard` | 8 × 6 squares, `0.667125` | Board layout and world units per square (same scale as before). |
| `calibration.flip_overrides` | `{}` | Manual corner-#1 orientation for a camera whose blue marker cannot be found, e.g. `{"5": [1, 0]}` = flip left/right for camera 5. |
| `calibration.max_reprojection_rms_px` | `2.0` | A camera fails if its corners fit worse than this. |
| `calibration.min_view_coverage` | `0.85` | A camera fails if less than this fraction of its 4DGS image falls inside its real view. |
| `calibration.warn_view_coverage` | `0.98` | Below this, a warning only: the uncovered edge is written as transparent background. Happens when the board is not centred in a view, which is easier to do without the green square. |

### Step 3: Run the Calibration

```bash
python Preprocess/calibrate_cameras.py
```

Add `--show` to open the 3D camera-position plot at the end, or `--video "path\to\file.mkv"` to calibrate a different recording. It takes a few seconds and prints one line per camera:

```
cam detector                 used  flip  fx/fy  rms px  max px  cover  side
  1 classic full-res           34 1,  0  0.566    0.78    1.97   100%  above (z>0)
  ...
```

What it does automatically:

1. Averages the first five frames and splits the grid into `num_cams` views.
2. Works with or without the green centering square in the recording. If the square is there (in any or all views, centred or not), it is painted over and any corner it touched is left out, so no invented pixels go into the fit. If it is not there, all 35 corners are used.
3. Finds the checkerboard with several OpenCV detectors in turn. Brightness and contrast tweaks (`CAMERAS_TO_ADJUST`) are no longer needed.
4. Finds the blue dot and numbers the corners so that corner #1 is next to it. This replaces the `flip_lr` / `flip_up` arrays.
5. Fits all cameras together: one focal length shared by the rig, a horizontal pixel scale per camera, and each camera's pose. OBS squeezes each 16:9 camera feed into a square tile, so pixels are about 9/16 as wide as they are tall. The old script had no way to represent this.
6. Writes `camera_parameters.json` to the folder of `calibration_path`, after backing up the previous file as `camera_parameters.backup_<date>.json`.

### Step 4: Check the Results

The script exits with an error and does **not** overwrite `camera_parameters.json` if any camera fails a check (not detected, no single blue marker, poor fit, the board mostly hidden by the green square, or the wrong number of cameras below the board). Warnings, such as a board that is a little off-centre in a view, are printed but do not stop it. It prints the reason for each camera. Fix the cause and re-run, or use `--force` to write the file anyway.

On success, open `Preprocess/Camera Calibration/calibrations/calibration_qc/`:

- `labeled_checkerboards.jpg`: every view with its corners numbered. The filled magenta dot is corner #1 and the magenta ring is the blue marker it was matched to; they should sit next to each other in every view. Red numbers are corners that were hidden by the green square and left out.
- `rectified_views.jpg`: each view exactly as 4DGS will receive it. The board should look undistorted and sit near the centre of every tile. (A green square recorded into the video appears as a wide rectangle here, because the squeeze is undone.)
- `camera_poses.png`: camera positions around the board. Check that the arrangement matches the rig.
- `calibration_report.json`: all numbers per camera.

Typical good values: `rms px` under about 1.2, `fx/fy` similar for every camera (about 0.56 with the current OBS scene, which squeezes 16:9 into square tiles; about 1.0 if a scene keeps square pixels), `cover` 100% when the board is centred.

> ⚠️ **Hide the green "squares" source in OBS before recording experiments.** Calibration tolerates it, but in an experiment video the square is burned into every frame and ends up in the SAM2 masks and the 4DGS training images.

### What changed for the rest of the pipeline

`camera_parameters.json` now also contains, for every camera, a `rectify_homography` and its fitted `intrinsics`, plus a top-level `virtual_camera` entry. `create_nerf_data_full.py` (Section 2.5) uses them automatically: instead of cutting a 1200 px box out of each view, it resamples the view into a square-pixel camera that matches `transform_matrix` and `camera_angle_x` exactly. On a synthetic 9-camera rig with known geometry, points projected from `transforms_train.json` (read the way 4DGaussians reads it) land within 0.7 px median of where they appear in the written images; with the old crop boxes, the median error was 27 px. `transform_matrix` keeps the same convention and units as before. Old calibration files without these entries still work with the old crop boxes.

### Fallback: the old manual scripts

`create_calibration_images.py` and `gen_calib_data_images.py` are unchanged. They only handle 8 cameras (the flip arrays have 8 entries), fail when the green square is in the recording, and assume square pixels. Use them only to reproduce an old calibration.

## 1.4 Recording Sample Videos

### Step 1: Physical Setup

> ⚠️ **Do not move or adjust the cameras from this point forward** — any shift will invalidate the prior calibration.

1. **Mount the platform:** Screw the platform onto the bars so it sits approximately 1 inch lower than the checkerboard position. This ensures the center plane of the vessel aligns with where the checkerboard was during calibration.
2. **Place the vessel:** Center the vessel in the capture area. Check all 8 camera feeds in OBS to confirm the vessel is centered and fully in frame. Adjust the vessel position as needed.
3. **Cover the setup:** Place the black covers over the entire apparatus to block out ambient light.
4. **Lighting:** Turn off the room lights and turn on the UV lamp.

### Step 2: Verify Camera Feeds

Switch to a different scene collection and switch back to "Camera" to confirm all 8 feeds are showing live footage. Re-adjust focus for each camera as needed via **Properties → Configure Video → Camera Control → Focus**.

### Step 3: Run the Experiment

Operate the linear actuator to pull the vessel according to your experiment parameters. For linear actuator setup and operation, refer to the [Linear Actuator Use Guide](linear-actuator-use-guide.md).

### Step 4: Record

1. Click **Start Recording** in OBS slightly before the pull begins
2. Continue recording through the full deformation
3. Click **Stop Recording** shortly after it ends

Including a small buffer before and after ensures the complete deformation event is captured.

### Step 5: Trim the Video

Open the recorded video in VLC player to scrub through the timeline and identify the timestamps where the deformation begins and ends. Note the start and end times, keeping a small buffer before and after.

Open `trim_video.py` and update the following variables at the top of the file:

```python
# File paths
VIDEO_PATH = r"C:\Users\elega\Videos\[experiment_name].mkv"
OUTPUT_PATH = r"C:\Users\elega\Videos\[experiment_name]_trimmed.mkv"

# Trim parameters (example — adjust to your video)
START_TIME = 2   # Start time in seconds
DURATION = 14    # Duration in seconds (not the end time)
```

Then run:

```bash
python trim_video.py
```

> 💡 `DURATION` is the length of the clip, not the end timestamp. For example, `START_TIME = 2` and `DURATION = 14` will export the segment from 2s to 16s.

### Step 6: Count Frames and Downsample

#### Part A: Count Video Frames

Open `count_video_frames.py` and update the `VIDEO_PATHS` list (around line 35) with the absolute paths to your trimmed videos (multiple video paths can be specified at once):

```python
VIDEO_PATHS = [
    r"C:\Users\elega\Videos\[experiment_name]_trimmed.mkv",
]
```

Optionally, adjust the `target_frames` variable (line 128, default `200`) to match your intended final frame count. Then run:

```bash
python count_video_frames.py
```

The script will output the following for each video:

- Filename, total frame count, resolution, FPS, and duration
- A recommended downsample factor to reach your target frame count (e.g., 1000 frames with a target of 200 → factor of 5)
- A ready-to-use `VIDEO_CONFIGS` block at the end of the output, which can be copied directly into `downsample_videos.py`

#### Part B: Downsample the Video

4DGS on a 3070Ti GPU can handle approximately 1000 total frames across all cameras. With 8 cameras, this works out to around 125 frames per camera — use this to guide your choice of downsample factor (e.g., 2, 3, 4). Note that the appropriate factor will change if the number of cameras changes.

Open `downsample_videos.py` and update the `VIDEO_CONFIGS` list (around line 6). The easiest approach is to copy and paste the `VIDEO_CONFIGS` block generated by `count_video_frames.py` directly into this script. Then run:

```bash
python downsample_videos.py
```

Output files are named automatically by appending `_ds_N` to the original filename (e.g., `[experiment_name]_ds_3.mkv`).

---

**Next:** [Part 2 — Preprocessing and NeRF Dataset Creation](02-preprocessing-and-nerf-dataset.md)
