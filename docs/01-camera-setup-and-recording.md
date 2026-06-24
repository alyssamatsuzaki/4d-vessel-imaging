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

## 1.3 Camera Calibration Processing

### Step 1: Set Up the Environment

Open a terminal, navigate to the 4D vessel imaging repository (the actual folder on disk may still be named `3D-vessel-imaging` unless you've renamed it — see path note below), and activate the environment:

```bash
cd C:\Users\elega\Documents\GitHub\3D-vessel-imaging
```

### Step 2: Configure Settings

Open `Preprocess/config.json` and set `calibration_video_path` to the video recorded in [Section 1.2](#12-recording-calibration-video).

The default scene dimensions (8-camera, 4080×4080, each view 1360×1360) are already configured — only adjust these if you recreated the scene from scratch with different dimensions.

> ⚠️ **Discrepancy:** the `config.json` currently checked into this repo is set to `num_cams: 9` with a 3×3 grid (`grid_rows: 3, grid_cols: 3`, `cam_width: 3180, cam_height: 2160`), not the 8-camera setup described throughout this manual. Before running calibration, confirm which is correct for your physical setup — if you have 8 cameras, update `num_cams` back to 8 and adjust the grid/dimensions accordingly; if a 9th camera was added, the flip arrays in `gen_calib_data_images.py` (see Step 5 below) will also need a 9th entry.

### Step 3: Extract Calibration Images

Run:

```bash
python Preprocess/create_calibration_images.py
```

This splits the first frame of the calibration video into individual camera images — one per camera, named `view_1.png`, `view_2.png`, etc. — and applies optional contrast/brightness adjustment and color suppression to specific cameras (configured via `CAMERAS_TO_ADJUST` near the top of the script) to help with checkerboard corner detection. Check that all images have been saved to:

```
Preprocess/calibrations/
```

> ⚠️ **Path mismatch:** `gen_calib_data_images.py` (next step) reads images from `Preprocess/Camera Calibration/calibrations/` — a different folder. Move/copy the saved images there, or update `IMAGES_PATH` in `gen_calib_data_images.py` to point at `Preprocess/calibrations/` instead, before continuing.

> 💡 If a camera consistently fails checkerboard detection in the next step due to glare, color noise, or low contrast, add its number to `CAMERAS_TO_ADJUST` in `create_calibration_images.py` and re-run, rather than only adjusting physical lighting.

### Step 4: Run Camera Calibration

Run:

```bash
python Preprocess/gen_calib_data_images.py
```

This step detects checkerboard corners in each image (reading from `Preprocess/Camera Calibration/calibrations/` — see the path mismatch warning above) and computes the camera positions and orientations.

If any cameras fail detection, re-record the calibration video with improved lighting and sharper focus, or manually adjust the lighting or contrast using photo editing software. Re-run the calibration until all 8 cameras are successfully detected.

On success, an XYZ graph will appear showing the virtual positions of all 8 cameras. Verify that all cameras are present and that their arrangement matches the physical setup — currently 4 cameras on top and 4 on the bottom. If the setup is not correct, proceed to Step 5.

### Step 5: Verify and Correct Checkerboard Orientation

The calibration uses corner #1 (marked by the blue dot) as the reference point for the coordinate system. Check that corner #1 appears at the blue dot's position in all 8 labeled images.

If any camera's orientation is wrong, open `gen_calib_data_images.py` and adjust the flip arrays for that camera:

```python
flip_lr = [0, 0, 1, 1, 1, 1, 1, 0]  # 1 = flip left/right
flip_up = [1, 1, 0, 1, 1, 0, 1, 0]  # 1 = flip up/down
```

> These arrays currently have 8 entries (one per camera). If `config.json`'s `num_cams` is set to 9 (see the discrepancy note above), you'll need to add a 9th entry to both arrays before running this script, or it will index out of range.

> 💡 Imagine the checkerboard as a phone screen — apply left/right or up/down flips until corner #1 lines up with the blue dot.

Re-run the script after each adjustment and verify the camera position graph matches your physical setup. Once all 8 cameras show corner #1 at the blue dot and the XYZ graph matches the real-world layout, calibration is complete and the parameters will be saved automatically.

> **Note:** A future update may incorporate an ArUco / ChArUco chessboard so the code can determine the absolute configuration automatically and eliminate the current flipping step.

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
