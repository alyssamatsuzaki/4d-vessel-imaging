# Currently still WIP

import sys, os, cv2, tempfile, shutil, subprocess, json
from PyQt6 import QtWidgets, QtGui, QtCore
import numpy as np
from PIL import Image

# Import SAM2 video predictor API (assumes these functions are available)
from sam2.build_sam import build_sam2_video_predictor

# Global flag for video saving type
DO_LOSSLESS = False

# ------------------------------------------------------------------------------
# Main Application Class: Camera-by-Camera Video Segmentation
# ------------------------------------------------------------------------------

class CameraByCameraVideoSegmentationApp(QtWidgets.QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("SAM2 Video Segmentation App - Camera by Camera Mode")
        self.resize(1280, 720)
        
        # Load grid layout config from config.json.
        self.config = self.load_config()
        self.grid_rows = self.config.get("grid_rows", 1)
        self.grid_cols = self.config.get("grid_cols", 1)
        self.view_width = self.config.get("view_width", 640)
        self.view_height = self.config.get("view_height", 480)
        self.total_cameras = self.grid_rows * self.grid_cols
        self.current_camera = 0  # Camera index: 0..total_cameras-1
        
        # Video and segmentation state variables.
        self.video_path = None
        self.video_frames = []      # List of full-frame QPixmaps
        self.video_frames_np = []   # List of full-frame numpy arrays
        self.total_frames = 0
        self.current_frame = 0

        # Segmentation data structures – using composite key (frame_idx, cam_idx)
        self.frame_masks = {}  # {(frame_idx, cam_idx): mask (numpy array)}
        self.points = {}       # {(frame_idx, cam_idx): list of [x, y] points}
        self.labels = {}       # {(frame_idx, cam_idx): list of labels (1 for positive, 0 for negative)}
        self.undo_stack = {}   # {(frame_idx, cam_idx): list of undo actions}

        self.key_frames = []   # List of frame indices with segmentation points (for current camera)

        self.playing = False
        self.propagation_in_progress = False
        self.mode = "view"  # Modes: "view", "add_points", "remove_points"
        
        self.temp_frames_dir = None
        
        # Initialize SAM2 predictor.
        self.init_sam2()
        # Set up the UI elements.
        self.init_ui()
        # Set up a timer for video playback.
        self.setup_timer()
    
    def load_config(self):
        config_path = r"C:\Users\elega\Documents\GitHub\3D-vessel-imaging\Preprocess\config.json"
        if os.path.exists(config_path):
            with open(config_path, "r") as f:
                config = json.load(f)
            print(f"Loaded config from {config_path}: {config}")
            return config
        default_config = {"grid_rows": 1, "grid_cols": 1, "view_width": 640, "view_height": 480}
        print(f"No config file found at {config_path}. Using default config: {default_config}")
        return default_config
    
    def init_sam2(self):
        # Update these paths as needed.
        sam2_checkpoint = "checkpoints/sam2.1_hiera_base_plus.pt"
        model_cfg = "configs/sam2.1/sam2.1_hiera_b+.yaml"
        self.predictor = build_sam2_video_predictor(model_cfg, sam2_checkpoint, device="cuda")
        self.inference_state = None
        print("Initialized SAM2 Video Predictor.")
    
    def init_ui(self):
        central_widget = QtWidgets.QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QtWidgets.QVBoxLayout(central_widget)
        
        # Graphics view for displaying the cropped camera view.
        self.scene = QtWidgets.QGraphicsScene(self)
        self.view = CustomGraphicsView(self.scene, self)
        self.view.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        self.view.setDragMode(QtWidgets.QGraphicsView.DragMode.ScrollHandDrag)
        main_layout.addWidget(self.view)
        
        # Video control buttons.
        video_control_layout = QtWidgets.QHBoxLayout()
        self.select_video_button = QtWidgets.QPushButton("Select Video")
        self.play_button = QtWidgets.QPushButton("Play")
        self.prev_frame_button = QtWidgets.QPushButton("Previous Frame")
        self.next_frame_button = QtWidgets.QPushButton("Next Frame")
        self.prev_key_frame_button = QtWidgets.QPushButton("Previous Key Frame")
        self.next_key_frame_button = QtWidgets.QPushButton("Next Key Frame")
        video_control_layout.addWidget(self.select_video_button)
        video_control_layout.addWidget(self.play_button)
        video_control_layout.addWidget(self.prev_frame_button)
        video_control_layout.addWidget(self.next_frame_button)
        video_control_layout.addWidget(self.prev_key_frame_button)
        video_control_layout.addWidget(self.next_key_frame_button)
        main_layout.addLayout(video_control_layout)
        
        # Camera navigation controls.
        camera_control_layout = QtWidgets.QHBoxLayout()
        self.previous_camera_button = QtWidgets.QPushButton("Previous Camera")
        self.next_camera_button = QtWidgets.QPushButton("Next Camera")
        self.camera_indicator = QtWidgets.QLabel(f"Camera: {self.current_camera + 1}/{self.total_cameras}")
        camera_control_layout.addWidget(self.previous_camera_button)
        camera_control_layout.addWidget(self.next_camera_button)
        camera_control_layout.addWidget(self.camera_indicator)
        main_layout.addLayout(camera_control_layout)
        
        # Slider and frame label for playback.
        slider_layout = QtWidgets.QHBoxLayout()
        self.slider = QtWidgets.QSlider(QtCore.Qt.Orientation.Horizontal)
        self.slider.setMinimum(0)
        self.slider.setMaximum(0)  # Updated after video load.
        self.slider.valueChanged.connect(self.slider_changed)
        self.frame_label = QtWidgets.QLabel("Frame: 0/0")
        slider_layout.addWidget(self.slider)
        slider_layout.addWidget(self.frame_label)
        main_layout.addLayout(slider_layout)
        
        # Segmentation controls.
        seg_control_layout = QtWidgets.QHBoxLayout()
        self.add_points_button = QtWidgets.QPushButton("Add Points")
        self.remove_points_button = QtWidgets.QPushButton("Remove Points")
        self.remove_all_points_button = QtWidgets.QPushButton("Remove All Points")
        self.propagate_button = QtWidgets.QPushButton("Propagate")
        self.restart_propagation_button = QtWidgets.QPushButton("Restart Propagation")
        self.undo_button = QtWidgets.QPushButton("Undo")
        self.save_masked_video_button = QtWidgets.QPushButton("Save Masked Video")
        self.quit_button = QtWidgets.QPushButton("Quit")

        seg_control_layout.addWidget(self.add_points_button)
        seg_control_layout.addWidget(self.remove_points_button)
        seg_control_layout.addWidget(self.remove_all_points_button)
        seg_control_layout.addWidget(self.propagate_button)
        seg_control_layout.addWidget(self.restart_propagation_button)
        seg_control_layout.addWidget(self.undo_button)
        seg_control_layout.addWidget(self.save_masked_video_button)
        seg_control_layout.addWidget(self.quit_button)
        main_layout.addLayout(seg_control_layout)
        
        # Connect button signals.
        self.select_video_button.clicked.connect(self.select_video)
        self.play_button.clicked.connect(self.play_pause)
        self.prev_frame_button.clicked.connect(self.prev_frame)
        self.next_frame_button.clicked.connect(self.next_frame)
        self.prev_key_frame_button.clicked.connect(self.prev_key_frame)
        self.next_key_frame_button.clicked.connect(self.next_key_frame)
        self.previous_camera_button.clicked.connect(self.previous_camera)
        self.next_camera_button.clicked.connect(self.next_camera)
        self.add_points_button.clicked.connect(lambda: self.set_mode("add_points"))
        self.remove_points_button.clicked.connect(lambda: self.set_mode("remove_points"))
        self.remove_all_points_button.clicked.connect(self.remove_all_points)
        self.propagate_button.clicked.connect(self.propagate)
        self.restart_propagation_button.clicked.connect(self.restart_propagation)
        self.undo_button.clicked.connect(self.undo_action)
        self.save_masked_video_button.clicked.connect(self.save_masked_video)
        self.quit_button.clicked.connect(self.close)
        
        # Add an Undo shortcut.
        undo_action = QtGui.QAction("Undo", self)
        undo_action.setShortcut(QtGui.QKeySequence.StandardKey.Undo)
        undo_action.triggered.connect(self.undo_action)
        self.addAction(undo_action)
    
    def setup_timer(self):
        self.timer = QtCore.QTimer()
        self.timer.timeout.connect(self.next_frame)
    
    def set_mode(self, mode):
        if self.propagation_in_progress:
            return
        self.mode = mode
        if mode == "add_points":
            self.view.setCursor(QtGui.QCursor(QtCore.Qt.CursorShape.CrossCursor))
            self.view.setDragMode(QtWidgets.QGraphicsView.DragMode.NoDrag)
        elif mode == "remove_points":
            self.view.setCursor(QtGui.QCursor(QtCore.Qt.CursorShape.CrossCursor))
            self.view.setDragMode(QtWidgets.QGraphicsView.DragMode.RubberBandDrag)
        else:
            self.view.setCursor(QtGui.QCursor(QtCore.Qt.CursorShape.ArrowCursor))
            self.view.setDragMode(QtWidgets.QGraphicsView.DragMode.ScrollHandDrag)
    
    def select_video(self):
        file_path, _ = QtWidgets.QFileDialog.getOpenFileName(
            self, "Select Video", "", "Video Files (*.mp4 *.avi *.mov *.mkv)"
        )
        if file_path:
            self.video_path = file_path
            self.load_video()
    
    def load_video(self):
        print("Loading video...")
        cap = cv2.VideoCapture(self.video_path)
        if not cap.isOpened():
            print("Error opening video file.")
            return
        
        # self.video_frames = []
        # self.video_frames_np = []
        # self.total_frames = 0

        
        # Create a temporary directory to store frame images.
        if self.temp_frames_dir and os.path.exists(self.temp_frames_dir):
            shutil.rmtree(self.temp_frames_dir)
        self.temp_frames_dir = tempfile.mkdtemp(prefix="video_frames_")
        
        frame_idx = 0
        while True:
            ret, frame = cap.read()
            if not ret:
                break
            # Convert from BGR to RGB.
            frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            self.video_frames_np.append(frame)
            self.total_frames += 1
            
            # Convert frame to QPixmap.
            h, w, ch = frame.shape
            bytes_per_line = ch * w
            qimg = QtGui.QImage(frame.data, w, h, bytes_per_line, QtGui.QImage.Format.Format_RGB888)
            self.video_frames.append(QtGui.QPixmap.fromImage(qimg))
            
            # Save frame to temporary directory (using a simple filename format).
            x = (self.current_camera % self.grid_cols) * self.view_width
            y = (self.current_camera // self.grid_cols) * self.view_height
            camera_crop = frame[y:y + self.view_height, x:x + self.view_width]
            frame_filename = os.path.join(self.temp_frames_dir, f"{frame_idx:05d}.jpg")
            cv2.imwrite(frame_filename, cv2.cvtColor(camera_crop, cv2.COLOR_RGB2BGR), [cv2.IMWRITE_JPEG_QUALITY, 90])
            frame_idx += 1
        
        cap.release()
        self.current_frame = 0
        self.slider.setMaximum(self.total_frames - 1)
        self.frame_label.setText(f"Frame: 1/{self.total_frames}")
        self.update_frame_display()
        
        # Initialize SAM2 inference state with the temporary frames.
        self.inference_state = self.predictor.init_state(video_path=self.temp_frames_dir)
        
        # Clear any previous segmentation state.
        self.frame_masks.clear()
        self.points.clear()
        self.labels.clear()
        self.undo_stack.clear()
        self.key_frames.clear()
        
        print(f"Loaded video: {self.video_path} ({self.total_frames} frames)")
    
    def update_frame_display(self):
        if not self.video_frames:
            return
        # Use the current full-frame image.
        full_pixmap = self.video_frames[self.current_frame]
        # Compute crop coordinates for the selected camera view.
        x = (self.current_camera % self.grid_cols) * self.view_width
        y = (self.current_camera // self.grid_cols) * self.view_height
        cropped_pixmap = full_pixmap.copy(x, y, self.view_width, self.view_height)
        
        self.scene.clear()
        self.scene.addPixmap(cropped_pixmap)
        
        # Draw the segmentation mask for the current (frame, camera) if available.
        key = (self.current_frame, self.current_camera)
        if key in self.frame_masks:
            mask = self.frame_masks[key]
            mask_img = Image.fromarray((mask.astype(np.uint8) * 255))
            mask_array = np.array(mask_img)
            # Create a tinted RGBA mask.
            tinted_mask = np.zeros((mask_array.shape[0], mask_array.shape[1], 4), dtype=np.uint8)
            tinted_mask[mask_array > 0] = [200, 255, 0, 200]
            mask_qimg = QtGui.QImage(
                tinted_mask.data, tinted_mask.shape[1], tinted_mask.shape[0],
                tinted_mask.shape[1]*4, QtGui.QImage.Format.Format_RGBA8888
            )
            mask_pix = QtGui.QPixmap.fromImage(mask_qimg)
            mask_item = QtWidgets.QGraphicsPixmapItem(mask_pix)
            mask_item.setZValue(1)
            self.scene.addItem(mask_item)
        
        # Draw segmentation points for the current view.
        if key in self.points:
            for (px, py), label in zip(self.points[key], self.labels.get(key, [])):
                color = QtGui.QColor(0, 0, 0) if label == 1 else QtGui.QColor(255, 0, 0)
                self.draw_point(QtCore.QPointF(px, py), color)
        
        self.slider.setValue(self.current_frame)
        self.frame_label.setText(f"Frame: {self.current_frame + 1}/{self.total_frames}")
    
    def draw_point(self, pos, color):
        point = self.scene.addEllipse(pos.x()-8, pos.y()-8, 16, 16, QtGui.QPen(color), QtGui.QColor(color))
        point.setZValue(2)
    
    def add_point(self, event):
        scene_pos = self.view.mapToScene(event.pos())
        key = (self.current_frame, self.current_camera)
        if self.scene.sceneRect().contains(scene_pos) and not self.propagation_in_progress:
            if self.mode == "add_points":
                pts = self.points.get(key, [])
                labs = self.labels.get(key, [])
                label = 1 if event.button() == QtCore.Qt.MouseButton.LeftButton else 0
                pts.append([scene_pos.x(), scene_pos.y()])
                labs.append(label)
                self.points[key] = pts
                self.labels[key] = labs
                self.draw_point(scene_pos, QtGui.QColor(0, 0, 0) if label == 1 else QtGui.QColor(255, 0, 0))
                # Record undo action.
                undo_list = self.undo_stack.get(key, [])
                undo_list.append(("add_point", len(pts)-1))
                self.undo_stack[key] = undo_list
                # Update mask for this view.
                self.update_mask_for_current_frame()
    
    def remove_points(self, rect):
        key = (self.current_frame, self.current_camera)
        if self.propagation_in_progress:
            return
        if key in self.points:
            pts = self.points[key]
            labs = self.labels.get(key, [])
            removed_indices = [i for i, (x, y) in enumerate(pts) if rect.contains(QtCore.QPointF(x, y))]
            if removed_indices:
                undo_list = self.undo_stack.get(key, [])
                # Save copies for undo.
                undo_list.append(("remove_points", removed_indices, pts.copy(), labs.copy()))
                self.undo_stack[key] = undo_list
                pts = [p for i, p in enumerate(pts) if i not in removed_indices]
                labs = [l for i, l in enumerate(labs) if i not in removed_indices]
                self.points[key] = pts
                self.labels[key] = labs
                self.update_mask_for_current_frame()
    
    def remove_all_points(self):
        key = (self.current_frame, self.current_camera)
        if self.propagation_in_progress:
            return
        if key in self.points:
            pts = self.points[key]
            labs = self.labels.get(key, [])
            undo_list = self.undo_stack.get(key, [])
            undo_list.append(("remove_all", pts.copy(), labs.copy()))
            self.undo_stack[key] = undo_list
            self.points[key] = []
            self.labels[key] = []
            if key in self.frame_masks:
                del self.frame_masks[key]
            self.update_frame_display()
    
    def undo_action(self):
        key = (self.current_frame, self.current_camera)
        if self.propagation_in_progress:
            return
        if key in self.undo_stack and self.undo_stack[key]:
            action = self.undo_stack[key].pop()
            if action[0] == "add_point":
                idx = action[1]
                if key in self.points:
                    del self.points[key][idx]
                    del self.labels[key][idx]
            elif action[0] == "remove_points":
                _, removed_indices, old_pts, old_labs = action
                self.points[key] = old_pts
                self.labels[key] = old_labs
            elif action[0] == "remove_all":
                old_pts, old_labs = action[1], action[2]
                self.points[key] = old_pts
                self.labels[key] = old_labs
            self.update_mask_for_current_frame()
    
    def update_mask_for_current_frame(self):
        key = (self.current_frame, self.current_camera)
        if key in self.points and len(self.points[key]) > 0:
            pts = np.array(self.points[key])
            labs = np.array(self.labels.get(key, []))
            try:
                # Run segmentation on the current view.
                _, out_obj_ids, out_mask_logits = self.predictor.add_new_points_or_box(
                    inference_state=self.inference_state,
                    frame_idx=self.current_frame,
                    obj_id=self.current_camera,
                    points=pts,
                    labels=labs
                )
                mask = (out_mask_logits[0] > 0.0).cpu().numpy().squeeze()
                self.frame_masks[key] = mask
            except Exception as e:
                print("Error during mask update:", e)
        self.update_frame_display()
    
    def next_frame(self):
        if not self.propagation_in_progress:
            if self.current_frame == self.total_frames - 1:
                self.current_frame = 0
            else:
                self.current_frame += 1
            self.update_frame_display()
    
    def prev_frame(self):
        if not self.propagation_in_progress:
            if self.current_frame == 0:
                self.current_frame = self.total_frames - 1
            else:
                self.current_frame -= 1
            self.update_frame_display()
    
    def next_key_frame(self):
        # Navigate to the next key frame for the current camera.
        key_frames_current = sorted([kf for kf in self.key_frames if kf > self.current_frame])
        if key_frames_current and not self.propagation_in_progress:
            self.current_frame = key_frames_current[0]
            self.update_frame_display()
    
    def prev_key_frame(self):
        key_frames_current = sorted([kf for kf in self.key_frames if kf < self.current_frame], reverse=True)
        if key_frames_current and not self.propagation_in_progress:
            self.current_frame = key_frames_current[0]
            self.update_frame_display()
    
    def slider_changed(self, value):
        if not self.propagation_in_progress:
            self.current_frame = value
            self.update_frame_display()
    
    def play_pause(self):
        if self.propagation_in_progress:
            return
        self.playing = not self.playing
        if self.playing:
            self.play_button.setText("Pause")
            self.timer.start(1000 // 60)  # Assuming 30 fps playback.
        else:
            self.play_button.setText("Play")
            self.timer.stop()
    
    def next_camera(self):
        if not self.propagation_in_progress:
            self.current_camera = (self.current_camera + 1) % self.total_cameras
            self.camera_indicator.setText(f"Camera: {self.current_camera + 1}/{self.total_cameras}")
            self.update_frame_display()
    
    def previous_camera(self):
        if not self.propagation_in_progress:
            self.current_camera = (self.current_camera - 1) % self.total_cameras
            self.camera_indicator.setText(f"Camera: {self.current_camera + 1}/{self.total_cameras}")
            self.update_frame_display()
    
    def propagate(self):
        if self.propagation_in_progress:
            return
        
        self.propagate_button.setText("Propagating")
        self.propagation_in_progress = True
        # Disable navigation and segmentation controls during propagation.
        controls = [
            self.play_button, self.next_frame_button, self.prev_frame_button,
            self.next_key_frame_button, self.prev_key_frame_button, self.add_points_button,
            self.remove_points_button, self.remove_all_points_button, self.undo_button, self.save_masked_video_button, self.next_camera_button, self.previous_camera_button
        ]
    
        for ctrl in controls:
            ctrl.setEnabled(False)
        
        # Start propagation in a separate thread for the current camera.
        camera_index = self.current_camera
        self.propagation_worker = PropagationWorker(
            self.predictor,
            self.inference_state,
            self.total_frames,
            self.points,
            self.labels,
            camera_index
        )
        self.propagation_worker.progress.connect(self.handle_propagation_progress)
        self.propagation_worker.finished.connect(self.handle_propagation_finished)
        self.propagation_thread = QtCore.QThread()
        self.propagation_worker.moveToThread(self.propagation_thread)
        self.propagation_thread.started.connect(self.propagation_worker.run)
        self.propagation_thread.start()
    
    def handle_propagation_progress(self, frame_idx, out_obj_ids, out_mask_logits):
        for obj_idx, obj_id in enumerate(out_obj_ids):
            if obj_id == self.current_camera:
                mask = np.squeeze(out_mask_logits[obj_idx].cpu().numpy())
                key = (frame_idx, self.current_camera)
                self.frame_masks[key] = mask

        self.current_frame = frame_idx
        self.slider.setValue(frame_idx)
        self.frame_label.setText(f"Frame: {frame_idx + 1}/{self.total_frames}")
        self.update_frame_display()

    
    def handle_propagation_finished(self):
        self.propagation_in_progress = False
        self.propagation_thread.quit()
        self.propagation_thread.wait()
        self.propagation_worker = None
        self.propagation_thread = None
        controls = [
            self.play_button, self.next_frame_button, self.prev_frame_button,
            self.next_key_frame_button, self.prev_key_frame_button, self.add_points_button,
            self.remove_points_button, self.remove_all_points_button, self.undo_button, self.save_masked_video_button, self.next_camera_button, self.previous_camera_button
        ]
        for ctrl in controls:
            ctrl.setEnabled(True)
        self.propagate_button.setText("Propagate")
        print("Propagation finished.")
    
    def restart_propagation(self):
        if self.propagation_in_progress:
            return
        # Clear segmentation data for the current camera in all frames.
        keys_to_clear = [key for key in self.points.keys() if key[1] == self.current_camera]
        for key in keys_to_clear:
            self.points[key] = []
            self.labels[key] = []
            if key in self.frame_masks:
                del self.frame_masks[key]
            if key in self.undo_stack:
                self.undo_stack[key] = []
        self.current_frame = 0
        self.update_frame_display()
        print("Cleared all masks and points for current camera. Ready for fresh propagation.")
    
    def save_masked_video(self):
        if not self.frame_masks:
            return
        temp_masked_dir = tempfile.mkdtemp(prefix="masked_frames_")
        for idx in range(self.total_frames):
            frame = self.video_frames_np[idx]
            # Create an empty output frame.
            output_frame = np.zeros_like(frame)
            # Reconstruct full frame by combining each camera’s masked region.
            for cam in range(self.total_cameras):
                x = (cam % self.grid_cols) * self.view_width
                y = (cam // self.grid_cols) * self.view_height
                key = (idx, cam)
                if key in self.frame_masks:
                    mask = np.squeeze(self.frame_masks[key])
                    region = frame[y:y + self.view_height, x:x + self.view_width]
                    masked_region = np.where(mask[..., None], region, 0)
                else:
                    masked_region = np.zeros((self.view_height, self.view_width, 3), dtype=frame.dtype)
                output_frame[y:y + self.view_height, x:x + self.view_width] = masked_region
            frame_filename = os.path.join(temp_masked_dir, f"frame_{idx:05d}.png")
            try:
                img = Image.fromarray(output_frame.astype(np.uint8))
                img.save(frame_filename)
            except Exception as e:
                print(f"Failed to save frame {idx}: {e}")
        fps = 30
        output_filter = "Lossless Video (*.avi *.mkv)" if DO_LOSSLESS else "Compressed Video (*.mp4 *.avi)"
        output_path, _ = QtWidgets.QFileDialog.getSaveFileName(self, "Save Masked Video", "", output_filter)
        if not output_path:
            return
        if DO_LOSSLESS:
            cmd = f'ffmpeg -y -framerate {fps} -i {temp_masked_dir}/frame_%05d.png -c:v ffv1 -qscale:v 0 "{output_path}"'
        else:
            cmd = f'ffmpeg -y -framerate {fps} -i {temp_masked_dir}/frame_%05d.png -c:v libx264 -preset slow -crf 18 -pix_fmt yuv420p "{output_path}"'
        subprocess.run(cmd, shell=True)
        print(f"Saved masked video with segmentation for {len(self.frame_masks)} masks.")
        shutil.rmtree(temp_masked_dir)
    
    def closeEvent(self, event):
        if self.temp_frames_dir and os.path.exists(self.temp_frames_dir):
            shutil.rmtree(self.temp_frames_dir)
        event.accept()

# ------------------------------------------------------------------------------
# Propagation Worker: Runs segmentation propagation for the current camera.
# ------------------------------------------------------------------------------

class PropagationWorker(QtCore.QObject):
    progress = QtCore.pyqtSignal(int, object, object)
    finished = QtCore.pyqtSignal()
    
    def __init__(self, predictor, inference_state, total_frames, points_dict, labels_dict, camera_index):
        super().__init__()
        self.predictor = predictor
        self.inference_state = inference_state
        self.total_frames = total_frames
        self.points_dict = points_dict
        self.labels_dict = labels_dict
        self.camera_index = camera_index
    
    def run(self):
        # Reset the prompt state
        self.predictor.reset_state(self.inference_state)

        # Rebuild prompt state from all frames for the given camera
        frame_indices = sorted({key[0] for key in self.points_dict.keys() if key[1] == self.camera_index})
        for frame_idx in frame_indices:
            key = (frame_idx, self.camera_index)
            pts = np.array(self.points_dict.get(key, []), dtype=np.float32)
            labs = np.array(self.labels_dict.get(key, []), dtype=np.int32)
            if len(pts) == 0:
                continue
            self.predictor.add_new_points_or_box(
                inference_state=self.inference_state,
                frame_idx=frame_idx,
                obj_id=self.camera_index,
                points=pts,
                labels=labs
            )

        # Propagate segmentation across frames
        for out_frame_idx, out_obj_ids, out_mask_logits in self.predictor.propagate_in_video(self.inference_state):
            self.progress.emit(out_frame_idx, out_obj_ids, out_mask_logits)  # <-- this line is what you're asking about

        self.finished.emit()

# ------------------------------------------------------------------------------
# Custom Graphics View for mouse events, zoom and pan.
# ------------------------------------------------------------------------------

class CustomGraphicsView(QtWidgets.QGraphicsView):
    def __init__(self, scene, parent_app):
        super().__init__(scene)
        self.parent_app = parent_app
        self.setTransformationAnchor(QtWidgets.QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setResizeAnchor(QtWidgets.QGraphicsView.ViewportAnchor.AnchorUnderMouse)
    
    def wheelEvent(self, event):
        if event.modifiers() & QtCore.Qt.KeyboardModifier.ControlModifier:
            factor = 1.2 if event.angleDelta().y() > 0 else 1 / 1.2
            self.scale(factor, factor)
        else:
            super().wheelEvent(event)
    
    def mousePressEvent(self, event):
        if self.parent_app.mode == "add_points":
            self.parent_app.add_point(event)
        elif self.parent_app.mode == "remove_points":
            self.setDragMode(QtWidgets.QGraphicsView.DragMode.RubberBandDrag)
        super().mousePressEvent(event)
    
    def mouseReleaseEvent(self, event):
        if self.parent_app.mode == "remove_points" and self.dragMode() == QtWidgets.QGraphicsView.DragMode.RubberBandDrag:
            rect = self.rubberBandRect()
            scene_rect = self.mapToScene(rect).boundingRect()
            self.parent_app.remove_points(scene_rect)
            self.setDragMode(QtWidgets.QGraphicsView.DragMode.NoDrag)
        super().mouseReleaseEvent(event)

# ------------------------------------------------------------------------------
# Main Execution
# ------------------------------------------------------------------------------

if __name__ == "__main__":
    app = QtWidgets.QApplication(sys.argv)
    window = CameraByCameraVideoSegmentationApp()
    window.show()
    sys.exit(app.exec())
