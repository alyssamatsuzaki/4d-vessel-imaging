"""
Automated multi-camera checkerboard calibration (manual Part 1.3, Steps 3-5 in one command).

    python Preprocess/calibrate_cameras.py                      # uses calibration_video_path from config.json
    python Preprocess/calibrate_cameras.py --video "C:/path/to/calibration.mkv"
    python Preprocess/calibrate_cameras.py --show               # also open the 3D camera-position plot

What it does, for every camera in the OBS grid (num_cams from config.json, e.g. 9):
  1. Averages the first few frames of the calibration recording and splits the grid into views.
  2. Paints over the green OBS centering square if it was recorded into the video, and ignores any
     checkerboard corner it covered (no invented pixels go into the solve).
  3. Detects the checkerboard with a cascade of OpenCV detectors (full res, half res, sector based).
  4. Finds the blue marker dot and numbers the corners so corner #1 is the one next to it.
     This replaces the hand-edited flip_lr / flip_up arrays of gen_calib_data_images.py.
  5. Solves all cameras together: one vertical focal length shared by the rig (same lens model),
     a horizontal pixel scale per camera, and each camera's pose. The OBS scene squeezes each 16:9
     feed into a square tile, so pixels are not square (fx/fy is about 9/16); fitting cameras one at a
     time cannot pin the focal length when the board is nearly face-on, the joint fit can.
  6. Builds the camera-to-world transform exactly as gen_calib_data_images.py did (same units,
     same "look at the board centre" convention), and a per-camera homography that resamples the
     view into a square-pixel virtual camera with field of view camera_angle_x. create_nerf_data_full.py
     applies that homography, so the images 4DGS trains on match transform_matrix and camera_angle_x.
  7. Writes camera_parameters.json (to config["calibration_path"]) and a calibration_qc/ folder with
     labelled corners, rectified previews, a camera-position plot and a JSON report.

The previous camera_parameters.json is backed up before it is replaced. If any camera fails a check
the script writes the QC folder, leaves camera_parameters.json untouched and exits with status 1
(use --force to write anyway).
"""

import argparse
import datetime
import json
import os
import shutil
import sys

import cv2
import numpy as np

# ----------------------------------------------------------------------------------------------
# Defaults (each can be overridden in config.json, see load_settings)
# ----------------------------------------------------------------------------------------------
DEFAULTS = {
    "squares_x": 8,                # checkerboard squares along the long side (7 inner corners)
    "squares_y": 6,                # checkerboard squares along the short side (5 inner corners)
    "square_size": 0.667125,       # world units per square; same SCALING_FACTOR as gen_calib_data_images.py
    "camera_angle_x": 0.418,       # field of view of the images handed to 4DGS (radians)
    "nerf_image_size": 1200,       # side length of those images (pixels)
    "frames_to_average": 5,        # frames averaged from the start of the calibration video
    "max_reprojection_rms_px": 2.0,
    "min_view_coverage": 0.85,     # below this a camera fails: the 4DGS image falls far outside its real view
    "warn_view_coverage": 0.98,    # below this only a warning: the uncovered edge is written as transparent
    "flip_overrides": {},          # {"5": [1, 0]} forces flip_lr/flip_up for camera 5 if its marker is unclear
    "expected_cameras_below_board": None,  # e.g. 4: checked against the solved layout when set
}

SUBPIX_WIN = 11                    # cornerSubPix half window, same as the original script
GREEN_DILATE = 7


# ----------------------------------------------------------------------------------------------
# Configuration
# ----------------------------------------------------------------------------------------------
def find_config(explicit):
    """Same lookup as the other Preprocess scripts ('..\\config.json' next to the script), then
    Preprocess/config.json itself."""
    if explicit:
        return os.path.abspath(explicit)
    here = os.path.dirname(os.path.abspath(__file__))
    for cand in (os.path.join(here, "..", "config.json"), os.path.join(here, "config.json")):
        if os.path.isfile(cand):
            return os.path.normpath(cand)
    sys.exit("config.json not found next to Preprocess/ or inside it; pass --config")


def load_settings(config_path, video_override):
    with open(config_path, "r") as f:
        cfg = json.load(f)
    s = dict(DEFAULTS)
    board = cfg.get("checkerboard", {})
    for k in ("squares_x", "squares_y", "square_size"):
        if k in board:
            s[k] = board[k]
    for k in ("camera_angle_x", "nerf_image_size"):
        if k in cfg:
            s[k] = cfg[k]
    for k, v in cfg.get("calibration", {}).items():
        s[k] = v
    s["video"] = video_override or cfg["calibration_video_path"]
    s["grid_rows"], s["grid_cols"] = cfg["grid_rows"], cfg["grid_cols"]
    s["view_w"], s["view_h"] = cfg["view_width"], cfg["view_height"]
    s["num_cams"] = cfg["num_cams"]
    s["calibration_path"] = cfg["calibration_path"]
    if s["num_cams"] > s["grid_rows"] * s["grid_cols"]:
        sys.exit(f"num_cams={s['num_cams']} does not fit a {s['grid_rows']}x{s['grid_cols']} grid")
    return s


# ----------------------------------------------------------------------------------------------
# Image helpers
# ----------------------------------------------------------------------------------------------
def read_calibration_frame(path, n_frames):
    cap = cv2.VideoCapture(path)
    if not cap.isOpened():
        sys.exit(f"Could not open calibration video: {path}")
    acc, used, first, last = None, 0, None, None
    while used < max(1, n_frames):
        ok, frame = cap.read()
        if not ok:
            break
        if acc is None:
            acc = np.zeros(frame.shape, np.float32)
            first = frame
        cv2.accumulate(frame, acc)
        last = frame
        used += 1
    cap.release()
    if used == 0:
        sys.exit(f"No frames could be read from {path}")
    motion = float(np.mean(cv2.absdiff(first, last)))
    return (acc / used).round().astype(np.uint8), used, motion


def split_grid(frame, s):
    views = []
    for i in range(s["num_cams"]):
        r, c = divmod(i, s["grid_cols"])
        views.append(frame[r * s["view_h"]:(r + 1) * s["view_h"], c * s["view_w"]:(c + 1) * s["view_w"]].copy())
    return views


def remove_green_overlay(view):
    """Paints over the OBS green centering square if it is in the recording. Saturated, bright green
    only (OpenCV hue 35-85), so dark board squares, grey paper and blue ink are never touched.
    Returns (view, None) unchanged when there is no green, so recordings without the square work too."""
    hsv = cv2.cvtColor(view, cv2.COLOR_BGR2HSV)
    mask = cv2.inRange(hsv, (35, 150, 120), (85, 255, 255))
    n, labels, stats, _ = cv2.connectedComponentsWithStats(mask)
    keep = np.zeros_like(mask)
    for k in range(1, n):
        if stats[k, cv2.CC_STAT_AREA] >= 30:          # ignore isolated compression speckles
            keep[labels == k] = 255
    if not keep.any():
        return view, None
    keep = cv2.dilate(keep, np.ones((GREEN_DILATE, GREEN_DILATE), np.uint8))
    return cv2.inpaint(view, keep, 5, cv2.INPAINT_TELEA), keep


def detect_board(gray, pattern):
    """Returns (corners Nx1x2 float32 in full-res pixels, method) or (None, None)."""
    full_flags = cv2.CALIB_CB_EXHAUSTIVE
    half_flags = cv2.CALIB_CB_EXHAUSTIVE | cv2.CALIB_CB_ADAPTIVE_THRESH | cv2.CALIB_CB_NORMALIZE_IMAGE
    sb_flags = cv2.CALIB_CB_EXHAUSTIVE | cv2.CALIB_CB_ACCURACY
    half = cv2.resize(gray, None, fx=0.5, fy=0.5, interpolation=cv2.INTER_AREA)
    clahe = cv2.createCLAHE(3.0, (8, 8)).apply(gray)
    attempts = [
        ("classic full-res", lambda: cv2.findChessboardCorners(gray, pattern, flags=full_flags), 1.0),
        ("classic half-res", lambda: cv2.findChessboardCorners(half, pattern, flags=half_flags), 2.0),
        ("sector-based full-res", lambda: cv2.findChessboardCornersSB(gray, pattern, flags=sb_flags), 1.0),
        ("sector-based half-res", lambda: cv2.findChessboardCornersSB(half, pattern, flags=sb_flags), 2.0),
        ("sector-based contrast-enhanced", lambda: cv2.findChessboardCornersSB(clahe, pattern, flags=sb_flags), 1.0),
    ]
    for name, fn, scale in attempts:
        ok, corners = fn()
        if ok:
            return (corners.astype(np.float32) * scale).reshape(-1, 1, 2), name
    return None, None


def flip_grid(arr, n_rows, n_cols, lr, up):
    """Same operation as apply_flip_operations in gen_calib_data_images.py."""
    g = arr.reshape((n_rows, n_cols) + arr.shape[1:])
    if lr:
        g = g[:, ::-1]
    if up:
        g = g[::-1]
    return g.reshape(arr.shape)


def find_marker(clean_view, corners, n_rows, n_cols):
    """Blue dot next to corner #1: saturated blue blob just outside the board.
    Dark checker squares read as weakly blue (low saturation); tape lies far from the board."""
    hsv = cv2.cvtColor(clean_view, cv2.COLOR_BGR2HSV)
    mask = cv2.inRange(hsv, (95, 90, 40), (130, 255, 255))
    n, labels, stats, centroids = cv2.connectedComponentsWithStats(mask)
    pts = corners.reshape(-1, 2)
    hull = cv2.convexHull(pts)
    grid = pts.reshape(n_rows, n_cols, 2)
    square_px = float(np.median(np.linalg.norm(np.diff(grid, axis=1), axis=2)))
    found = []
    for k in range(1, n):
        if stats[k, cv2.CC_STAT_AREA] < 300:
            continue
        if hsv[..., 1][labels == k].mean() < 125:
            continue
        d = cv2.pointPolygonTest(hull, (float(centroids[k][0]), float(centroids[k][1])), True) / square_px
        if -4.0 <= d <= -1.0:
            found.append(centroids[k])
    return found


# ----------------------------------------------------------------------------------------------
# Geometry
# ----------------------------------------------------------------------------------------------
def legacy_transform(rvec, tvec, center):
    """Camera-to-world matrix exactly as built in gen_calib_data_images.py (NeRF/OpenGL convention)."""
    R0, _ = cv2.Rodrigues(rvec)
    R0 = R0.T
    transform_matrix = np.eye(4)
    T = -np.dot(R0, tvec.flatten())
    T += [-center[0], -center[1], center[2]]
    direction = -T / np.linalg.norm(T)
    new_z = direction
    orig_x = R0[:, 0]
    proj_x = orig_x - np.dot(orig_x, new_z) * new_z
    proj_x /= np.linalg.norm(proj_x)
    new_y = np.cross(new_z, proj_x)
    R = np.vstack((proj_x, new_y, new_z))
    T[0] = -T[0]
    T[1] = -T[1]
    transform_matrix[:3, 3] = T
    R[1, :] = -R[1, :]
    R[2, :] = -R[2, :]
    R[:, 0] = -R[:, 0]
    R[:, 1] = -R[:, 1]
    transform_matrix[:3, :3] = R.T
    return transform_matrix


# world' (the frame transform_matrix lives in) = M @ (X_board - center)
M_WORLD = np.diag([-1.0, -1.0, 1.0])


def virtual_K(s):
    size = s["nerf_image_size"]
    f = (size / 2.0) / np.tan(s["camera_angle_x"] / 2.0)
    c = (size - 1) / 2.0
    return np.array([[f, 0, c], [0, f, c], [0, 0, 1.0]])


def opencv_w2c_from_c2w(c2w):
    """How 4DGaussians reads a Blender/NeRF frame: flip y,z of c2w, invert."""
    c = np.array(c2w, dtype=np.float64).copy()
    c[:3, 1:3] *= -1
    w2c = np.linalg.inv(c)
    return w2c[:3, :3], w2c[:3, 3]


def rectify_homography(K_real, rvec, c2w, K_virt):
    """Maps pixels of the real view to the virtual camera that transform_matrix describes.
    Both cameras share an optical centre, so this is a pure-rotation homography."""
    R_real, _ = cv2.Rodrigues(rvec)
    R_real_world = R_real @ M_WORLD            # rotation from world' into the real camera
    R_virt, _ = opencv_w2c_from_c2w(c2w)
    H = K_virt @ R_virt @ R_real_world.T @ np.linalg.inv(K_real)
    return H / H[2, 2]


def solve_rig(cams, w, h, crit):
    """Bundle fit over all cameras: one vertical focal length fy (same lens model on every camera),
    a horizontal pixel scale per camera (fx_i = aspect_i * fy, set by how OBS scales each source),
    principal point at the view centre, no lens distortion, and one pose per camera.
    Fitting each camera alone cannot fix the focal length when its view of the board is close to
    face-on; sharing fy across the rig removes that ambiguity."""
    from scipy.optimize import least_squares

    cx, cy = (w - 1) / 2.0, (h - 1) / 2.0
    flags = (cv2.CALIB_USE_INTRINSIC_GUESS | cv2.CALIB_FIX_PRINCIPAL_POINT | cv2.CALIB_ZERO_TANGENT_DIST
             | cv2.CALIB_FIX_K1 | cv2.CALIB_FIX_K2 | cv2.CALIB_FIX_K3)
    fys, aspects = [], []
    for c in cams:
        K0 = np.array([[2.0 * h, 0, cx], [0, 2.0 * h, cy], [0, 0, 1.0]])
        _, K, _, _, _ = cv2.calibrateCamera([c["_obj"]], [c["_img"]], (w, h), K0, np.zeros(5), flags=flags, criteria=crit)
        a, f = K[0, 0] / K[1, 1], K[1, 1]
        if 0.3 < a < 3.0 and 0.5 * h < f < 20 * h:
            fys.append(f); aspects.append(a)
    fy0 = float(np.median(fys)) if fys else 2.0 * h
    a0 = float(np.median(aspects)) if aspects else 1.0

    n = len(cams)
    x0 = [fy0] + [a0] * n
    for c in cams:
        K0 = np.array([[a0 * fy0, 0, cx], [0, fy0, cy], [0, 0, 1.0]])
        _, r, t = cv2.solvePnP(c["_obj"], c["_img"], K0, None, flags=cv2.SOLVEPNP_IPPE)
        _, r, t = cv2.solvePnP(c["_obj"], c["_img"], K0, None, r, t, True)
        x0 += list(r.ravel()) + list(t.ravel())

    def residuals(x):
        fy, out = x[0], []
        for i, c in enumerate(cams):
            K = np.array([[x[1 + i] * fy, 0, cx], [0, fy, cy], [0, 0, 1.0]])
            o = 1 + n + 6 * i
            q, _ = cv2.projectPoints(c["_obj"], x[o:o + 3], x[o + 3:o + 6], K, None)
            out.append((q[:, 0] - c["_img"][:, 0]).ravel())
        return np.concatenate(out)

    sol = least_squares(residuals, np.array(x0), x_scale="jac")
    r = sol.fun.reshape(-1, 2)
    dof = max(1, sol.fun.size - sol.x.size)
    cov = np.linalg.pinv(sol.jac.T @ sol.jac) * (sol.fun ** 2).sum() / dof
    sd = np.sqrt(np.clip(np.diag(cov), 0, None))
    poses = [(sol.x[1 + n + 6 * i:1 + n + 6 * i + 3], sol.x[1 + n + 6 * i + 3:1 + n + 6 * i + 6]) for i in range(n)]
    rms = float(np.sqrt((r ** 2).sum(axis=1).mean()))
    return float(sol.x[0]), sol.x[1:1 + n], poses, rms, float(sd[0]), sd[1:1 + n]


# ----------------------------------------------------------------------------------------------
# Main
# ----------------------------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", help="path to config.json (default: same lookup as the other Preprocess scripts)")
    ap.add_argument("--video", help="calibration video (default: calibration_video_path in config.json)")
    ap.add_argument("--out", help="output folder (default: folder of calibration_path in config.json)")
    ap.add_argument("--force", action="store_true", help="write camera_parameters.json even if a check fails")
    ap.add_argument("--show", action="store_true", help="open the 3D camera-position plot when done")
    args = ap.parse_args()

    config_path = find_config(args.config)
    s = load_settings(config_path, args.video)
    out_dir = os.path.abspath(args.out) if args.out else os.path.dirname(os.path.abspath(s["calibration_path"]))
    params_path = os.path.join(out_dir, "camera_parameters.json")
    qc_dir = os.path.join(out_dir, "calibration_qc")
    os.makedirs(qc_dir, exist_ok=True)

    print(f"Config:  {config_path}")
    print(f"Video:   {s['video']}")
    print(f"Cameras: {s['num_cams']} in a {s['grid_rows']}x{s['grid_cols']} grid of {s['view_w']}x{s['view_h']} views")

    frame, used, motion = read_calibration_frame(s["video"], s["frames_to_average"])
    exp_h, exp_w = s["grid_rows"] * s["view_h"], s["grid_cols"] * s["view_w"]
    if frame.shape[0] < exp_h or frame.shape[1] < exp_w:
        sys.exit(f"Video is {frame.shape[1]}x{frame.shape[0]} but the config grid needs {exp_w}x{exp_h}")
    print(f"Averaged {used} frame(s); mean change first->last frame {motion:.2f} grey levels")
    if motion > 6:
        print("  WARNING: the image changes between the averaged frames; the board or a camera may have moved")

    n_cols = s["squares_y"] - 1                  # corners per detected row (5 for an 8x6 board)
    n_rows = s["squares_x"] - 1                  # detected rows (7)
    pattern = (n_cols, n_rows)
    objp = np.zeros((n_rows * n_cols, 3), np.float32)
    objp[:, :2] = np.mgrid[0:n_cols, 0:n_rows].T.reshape(-1, 2) * s["square_size"]
    center = objp.mean(axis=0)
    K_v = virtual_K(s)
    size = s["nerf_image_size"]
    crit = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 100, 1e-6)
    overrides = {str(k): v for k, v in s["flip_overrides"].items()}

    views = split_grid(frame, s)
    cams, problems, warnings = [], [], []
    labelled, rectified = {}, {}
    for i, view in enumerate(views):
        cam_no = i + 1
        rec = {"camera": cam_no}
        cams.append(rec)
        cv2.imwrite(os.path.join(qc_dir, f"view_{cam_no}.png"), view)
        clean, overlay = remove_green_overlay(view)
        rec["green_overlay_found"] = overlay is not None
        gray = cv2.cvtColor(clean, cv2.COLOR_BGR2GRAY)

        corners, method = detect_board(gray, pattern)
        if corners is None and overlay is not None:
            # last resort: the unedited view, in case the paint-over hurt more than it helped
            raw_gray = cv2.cvtColor(view, cv2.COLOR_BGR2GRAY)
            corners, method = detect_board(raw_gray, pattern)
            if corners is not None:
                gray, method = raw_gray, method + " (unedited view)"
        if corners is None:
            if np.percentile(clean, 99) < 20:          # black apart from the OBS overlay
                msg = "view is black (camera not live, or num_cams/grid wrong)"
            else:
                msg = "checkerboard not detected (check focus, glare, and that the whole board is in view)"
            rec["error"] = msg
            problems.append(f"Camera {cam_no}: {msg}")
            labelled[cam_no] = view.copy(); rectified[cam_no] = np.zeros((size, size, 3), np.uint8)
            continue
        rec["detector"] = method
        corners = cv2.cornerSubPix(gray, corners, (SUBPIX_WIN, SUBPIX_WIN), (-1, -1), crit)

        # Orientation: corner #1 next to the blue marker (or a manual override from config)
        if str(cam_no) in overrides:
            lr, up = overrides[str(cam_no)]
            rec["orientation"] = "flip_overrides in config.json"
            marker = None
        else:
            markers = find_marker(clean, corners, n_rows, n_cols)
            if len(markers) != 1:
                msg = (f"found {len(markers)} blue marker candidates next to the board, need exactly 1; "
                       f"fix the marker or set calibration.flip_overrides[\"{cam_no}\"] in config.json")
                rec["error"] = msg
                problems.append(f"Camera {cam_no}: {msg}")
                labelled[cam_no] = view.copy(); rectified[cam_no] = np.zeros((size, size, 3), np.uint8)
                continue
            marker = markers[0]
            best = min(((np.linalg.norm(flip_grid(corners, n_rows, n_cols, a, b)[0, 0] - marker), a, b)
                        for a in (0, 1) for b in (0, 1)))
            _, lr, up = best
            rec["orientation"] = "blue marker"
            rec["corner1_to_marker_px"] = round(float(best[0]), 1)
        rec["flip_lr"], rec["flip_up"] = int(lr), int(up)
        corners = flip_grid(corners, n_rows, n_cols, lr, up)

        # Drop corners whose refinement window touched painted-over (or green) pixels
        keep = np.ones(len(corners), bool)
        if overlay is not None:
            reach = cv2.dilate(overlay, np.ones((2 * SUBPIX_WIN + 5, 2 * SUBPIX_WIN + 5), np.uint8))
            for k, (x, y) in enumerate(corners[:, 0]):
                xi, yi = int(round(x)), int(round(y))
                if 0 <= yi < reach.shape[0] and 0 <= xi < reach.shape[1] and reach[yi, xi]:
                    keep[k] = False
        if keep.sum() < 0.6 * len(keep):
            msg = f"green overlay covers {int((~keep).sum())} of {len(keep)} corners; move the board off the green square"
            rec["error"] = msg
            problems.append(f"Camera {cam_no}: {msg}")
            labelled[cam_no] = view.copy(); rectified[cam_no] = np.zeros((size, size, 3), np.uint8)
            continue
        rec["corners_used"] = int(keep.sum())
        rec["corners_dropped_under_overlay"] = [int(k + 1) for k in np.nonzero(~keep)[0]]
        obj_k, img_k = objp[keep], corners[keep]

        rec["_view"], rec["_corners"], rec["_keep"], rec["_marker"] = view, corners, keep, marker
        rec["_obj"], rec["_img"] = obj_k, img_k

    # ------------------------------------------------------------------------------------------
    # Joint solve over every detected camera
    # ------------------------------------------------------------------------------------------
    ok_cams = [c for c in cams if "error" not in c]
    w, h = s["view_w"], s["view_h"]
    if ok_cams:
        fy, aspects, poses, joint_rms, fy_sd, aspect_sd = solve_rig(ok_cams, w, h, crit)
        print(f"Joint fit: shared fy {fy:.0f} +/- {fy_sd:.0f} px, RMS {joint_rms:.2f} px over {len(ok_cams)} cameras")
        for c, a_i, a_sd, (rvec, tvec) in zip(ok_cams, aspects, aspect_sd, poses):
            c["_K"] = np.array([[a_i * fy, 0, (w - 1) / 2.0], [0, fy, (h - 1) / 2.0], [0, 0, 1.0]])
            c["_rvec"], c["_tvec"] = rvec.reshape(3, 1), tvec.reshape(3, 1)
            c["pixel_aspect_sd"] = round(float(a_sd), 4)
    else:
        fy = fy_sd = joint_rms = None

    for rec in cams:
        if "error" in rec:
            continue
        cam_no, view, corners, keep, marker = rec["camera"], rec["_view"], rec["_corners"], rec["_keep"], rec["_marker"]
        obj_k, img_k, K, rvec, tvec = rec["_obj"], rec["_img"], rec["_K"], rec["_rvec"], rec["_tvec"]
        proj, _ = cv2.projectPoints(obj_k, rvec, tvec, K, None)
        err = np.linalg.norm(proj[:, 0] - img_k[:, 0], axis=1)
        rec["fx"], rec["fy"] = round(float(K[0, 0]), 1), round(float(K[1, 1]), 1)
        rec["pixel_aspect_fx_over_fy"] = round(float(K[0, 0] / K[1, 1]), 3)
        rec["reprojection_rms_px"] = round(float(np.sqrt(np.mean(err ** 2))), 3)
        rec["reprojection_max_px"] = round(float(err.max()), 3)
        R, _ = cv2.Rodrigues(rvec)
        C = (-R.T @ tvec).ravel()
        rec["position_board_frame"] = [round(float(v), 3) for v in C]
        rec["side_of_board"] = "below (z<0)" if C[2] < 0 else "above (z>0)"
        rec["distance_to_board_centre"] = round(float(np.linalg.norm(C - center)), 3)

        # transform_matrix (unchanged convention) + homography into the matching virtual camera
        c2w = legacy_transform(rvec, tvec, center)
        H = rectify_homography(K, rvec, c2w, K_v)
        # check: board corners through the virtual camera vs the observed corners warped by H
        Rv, tv_virt = opencv_w2c_from_c2w(c2w)
        world_pts = (M_WORLD @ (obj_k - center).T).T
        pv, _ = cv2.projectPoints(world_pts, cv2.Rodrigues(Rv)[0], tv_virt, K_v, None)
        warped_obs = cv2.perspectiveTransform(img_k.reshape(-1, 1, 2).astype(np.float64), H)
        verr = np.linalg.norm(pv[:, 0] - warped_obs[:, 0], axis=1)
        rec["rectified_reprojection_rms_px"] = round(float(np.sqrt(np.mean(verr ** 2))), 3)
        rect = cv2.warpPerspective(view, H, (size, size), flags=cv2.INTER_LINEAR, borderValue=0)
        cover = cv2.warpPerspective(np.full((h, w), 255, np.uint8), H, (size, size), flags=cv2.INTER_NEAREST, borderValue=0)
        rec["rectified_coverage"] = round(float((cover > 0).mean()), 4)

        # legacy crop box (kept so old tools still work): 1200 px around the projected board centre
        cpx, _ = cv2.projectPoints(center.reshape(1, 3), rvec, tvec, K, None)
        cx, cy = cpx.ravel() + 1
        half = 600
        rec["top_left"] = [int(max(cx - half, 0)), int(max(cy - half, 0))]
        rec["bottom_right"] = [int(min(cx + half, w)), int(min(cy + half, h))]

        rec["_K"], rec["_c2w"], rec["_H"], rec["_C"], rec["_R"] = K, c2w, H, C, R

        # checks
        if rec["reprojection_rms_px"] > s["max_reprojection_rms_px"]:
            problems.append(f"Camera {cam_no}: reprojection RMS {rec['reprojection_rms_px']} px > "
                            f"{s['max_reprojection_rms_px']} px (blur, glare, or a mis-numbered board)")
        if rec["rectified_coverage"] < s["min_view_coverage"]:
            problems.append(f"Camera {cam_no}: only {rec['rectified_coverage']:.0%} of the {size}px NeRF image "
                            f"is inside this camera's view; centre the board in this view or lower camera_angle_x")
        elif rec["rectified_coverage"] < s["warn_view_coverage"]:
            warnings.append(f"Camera {cam_no}: {rec['rectified_coverage']:.0%} of the {size}px NeRF image is inside "
                            f"the view; the rest is written as transparent background (board not centred in this view)")
        if not (0.3 < rec["pixel_aspect_fx_over_fy"] < 3.0) or rec["pixel_aspect_sd"] > 0.05:
            problems.append(f"Camera {cam_no}: pixel aspect {rec['pixel_aspect_fx_over_fy']} "
                            f"(+/- {rec['pixel_aspect_sd']}) is implausible or poorly determined")

        # QC images
        lab = view.copy()
        cv2.drawChessboardCorners(lab, pattern, corners, True)
        for k, (x, y) in enumerate(corners[:, 0]):
            col = (0, 200, 0) if keep[k] else (0, 0, 255)
            cv2.putText(lab, str(k + 1), (int(x), int(y)), cv2.FONT_HERSHEY_SIMPLEX, 0.9, col, 2, cv2.LINE_AA)
        if marker is not None:
            cv2.circle(lab, (int(marker[0]), int(marker[1])), 30, (255, 0, 255), 4)
        x1, y1 = corners[0, 0]
        cv2.circle(lab, (int(x1), int(y1)), 14, (255, 0, 255), -1)
        cv2.imwrite(os.path.join(qc_dir, f"view_{cam_no}_labeled.png"), lab)
        labelled[cam_no] = lab
        cv2.imwrite(os.path.join(qc_dir, f"view_{cam_no}_rectified.png"), rect)
        rectified[cam_no] = rect

    # Layout check
    ok_cams = [c for c in cams if "error" not in c]
    below = sum(1 for c in ok_cams if c["position_board_frame"][2] < 0)
    exp_below = s["expected_cameras_below_board"]
    if exp_below is not None and len(ok_cams) == s["num_cams"] and below != exp_below:
        problems.append(f"{below} cameras solved below the board but expected_cameras_below_board is {exp_below}; "
                        f"a camera whose marker or numbering is wrong lands on the wrong side")

    # Contact sheets + pose plot
    def sheet(imgs, tile, name):
        tiles = []
        for k, im in enumerate(imgs):
            t = cv2.resize(im, (tile, tile), interpolation=cv2.INTER_AREA)
            cv2.putText(t, f"cam {k + 1}", (10, 36), cv2.FONT_HERSHEY_SIMPLEX, 1.1, (0, 0, 255), 3, cv2.LINE_AA)
            tiles.append(t)
        cols = s["grid_cols"]
        while len(tiles) % cols:
            tiles.append(np.zeros_like(tiles[0]))
        rows = [np.hstack(tiles[r:r + cols]) for r in range(0, len(tiles), cols)]
        cv2.imwrite(os.path.join(qc_dir, name), np.vstack(rows), [cv2.IMWRITE_JPEG_QUALITY, 88])
    sheet([labelled[k] for k in sorted(labelled)], 600, "labeled_checkerboards.jpg")
    sheet([rectified[k] for k in sorted(rectified)], 600, "rectified_views.jpg")
    if ok_cams:
        plot_poses(ok_cams, objp, center, os.path.join(qc_dir, "camera_poses.png"), args.show)

    # Report
    report = {
        "generated_at": datetime.datetime.now().isoformat(timespec="seconds"),
        "video": s["video"], "config": config_path, "frames_averaged": used,
        "num_cams": s["num_cams"], "cameras_detected": len(ok_cams), "cameras_below_board": below,
        "shared_fy_px": None if fy is None else round(float(fy), 1),
        "shared_fy_sd_px": None if fy_sd is None else round(float(fy_sd), 1),
        "joint_rms_px": None if joint_rms is None else round(float(joint_rms), 3),
        "virtual_camera": {"camera_angle_x": s["camera_angle_x"], "size": size, "focal_px": round(float(K_v[0, 0]), 2)},
        "passed": not problems, "problems": problems, "warnings": warnings,
        "cameras": [{k: v for k, v in c.items() if not k.startswith("_")} for c in cams],
    }
    with open(os.path.join(qc_dir, "calibration_report.json"), "w") as f:
        json.dump(report, f, indent=2)

    print()
    print(f"{'cam':>3} {'detector':<24} {'used':>4} {'flip':>5} {'fx/fy':>6} {'rms px':>7} {'max px':>7} {'cover':>6}  side")
    for c in cams:
        if "error" in c:
            print(f"{c['camera']:>3} FAILED: {c['error']}")
            continue
        print(f"{c['camera']:>3} {c['detector']:<24} {c['corners_used']:>4} {c['flip_lr']},{c['flip_up']:>3} "
              f"{c['pixel_aspect_fx_over_fy']:>6.3f} {c['reprojection_rms_px']:>7.2f} {c['reprojection_max_px']:>7.2f} "
              f"{c['rectified_coverage']:>6.0%}  {c['side_of_board']}")
    print(f"\n{below} of {len(ok_cams)} solved cameras are below the board, {len(ok_cams) - below} above.")
    print(f"QC images and report: {qc_dir}")

    if warnings:
        print("\nWarnings (calibration still usable):")
        for wmsg in warnings:
            print("  - " + wmsg)

    if problems:
        print("\nCHECKS FAILED:")
        for p in problems:
            print("  - " + p)
        if not args.force or len(ok_cams) == 0:
            print("\ncamera_parameters.json was NOT written. Fix the issues above and re-run (or use --force).")
            sys.exit(1)
        print("\n--force given: writing camera_parameters.json despite the failed checks.")

    params = {
        "format_version": 2,
        "generated_by": "Preprocess/calibrate_cameras.py",
        "generated_at": report["generated_at"],
        "calibration_video": s["video"],
        # Intrinsics of the images create_nerf_data_full.py writes (after rectify_homography):
        "camera_matrix": K_v.tolist(),
        "distortion_coefficients": [[0.0, 0.0, 0.0, 0.0, 0.0]],
        "virtual_camera": {"camera_angle_x": s["camera_angle_x"], "width": size, "height": size},
    }
    for c in ok_cams:
        params[f"Camera {c['camera']}"] = {
            "top_left": c["top_left"],
            "bottom_right": c["bottom_right"],
            "transform_matrix": c["_c2w"].tolist(),
            "rectify_homography": c["_H"].tolist(),
            "intrinsics": {"fx": float(c["_K"][0, 0]), "fy": float(c["_K"][1, 1]),
                           "cx": float(c["_K"][0, 2]), "cy": float(c["_K"][1, 2])},
            "reprojection_rms_px": c["reprojection_rms_px"],
        }
    os.makedirs(out_dir, exist_ok=True)
    if os.path.exists(params_path):
        stamp = datetime.datetime.fromtimestamp(os.path.getmtime(params_path)).strftime("%Y-%m-%d_%H-%M-%S")
        backup = os.path.join(out_dir, f"camera_parameters.backup_{stamp}.json")
        shutil.copy2(params_path, backup)
        print(f"Previous parameters backed up to {backup}")
    with open(params_path, "w") as f:
        json.dump(params, f, indent=4)
    print(f"Camera parameters saved to {params_path}")


def plot_poses(cams, objp, center, path, show):
    import matplotlib
    if not show:
        matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    P = np.array([c["_C"] for c in cams])
    lim = float(np.abs(P - center).max()) * 1.1
    fig = plt.figure(figsize=(14, 6.5))
    for j, (elev, azim, title) in enumerate([(20, -60, "Camera positions (board frame)"),
                                             (0, 0, "Side view: above the board orange, below blue")]):
        ax = fig.add_subplot(1, 2, j + 1, projection="3d")
        ax.scatter(objp[:, 0], objp[:, 1], objp[:, 2], c="k", s=6)
        ax.scatter([objp[0, 0]], [objp[0, 1]], [0], c="m", s=60)
        for c in cams:
            p = c["_C"]
            look = c["_R"].T @ np.array([0, 0, 1.0])
            col = "tab:blue" if p[2] < 0 else "tab:orange"
            ax.scatter(*p, c=col, s=40)
            ax.text(*p, f" {c['camera']}", color=col, fontsize=11)
            ax.plot(*np.c_[p, p + look * 0.35 * np.linalg.norm(p - center)], color=col, lw=1)
        ax.set_xlim(center[0] - lim, center[0] + lim)
        ax.set_ylim(center[1] - lim, center[1] + lim)
        ax.set_zlim(-lim, lim)
        ax.set_box_aspect((1, 1, 1))
        ax.view_init(elev=elev, azim=azim)
        ax.set_xlabel("X"); ax.set_ylabel("Y"); ax.set_zlabel("Z")
        ax.set_title(title)
    fig.text(0.5, 0.02, "magenta: corner #1", ha="center")
    fig.tight_layout()
    fig.savefig(path, dpi=110)
    if show:
        plt.show()
    plt.close(fig)


if __name__ == "__main__":
    main()
