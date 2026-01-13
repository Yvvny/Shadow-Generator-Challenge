import sys
import cv2
import numpy as np
from PyQt6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, 
                             QHBoxLayout, QLabel, QSlider, QPushButton, QMessageBox, QCheckBox)
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QImage, QPixmap

class ShadowGenerator(QMainWindow):

    def __init__(self):
        super().__init__()
        self.setWindowTitle("Shadow Generator - Production Candidate")
        self.setFixedSize(1200, 850) 

        # === Configuration Parameters ===
        # Initial lighting and rendering defaults tailored for the demo scene.
        self.angle = 120       # Light source direction (degrees)
        self.elevation = 75    # Light source elevation (controls shadow length)
        self.blur_radius = 21  # Gaussian blur kernel size (simulates soft shadows)
        self.opacity = 0.65    # Shadow alpha transparency
        self.scale_len = 1.0   # Global scaler for shadow length
        self.depth_strength = 15  # Magnitude of pixel displacement based on depth map
        
        # Subject State
        self.subject_scale = 45   # Subject scale relative to background height (%)
        self.show_subject_flag = True # Toggle for debugging shadow layer

        try:
            # === Asset Loading ===
            # IMREAD_UNCHANGED is critical to preserve the 4th Alpha channel for transparency.
            self.fg_img_base = cv2.imread("foreground.png", cv2.IMREAD_UNCHANGED)
            self.bg_img_base = cv2.imread("background.jpg")
            
            # Load Depth Map (Supports standard image formats like PNG/WebP)
            # This map encodes distance: Warm colors = Near, Cool colors = Far.
            self.depth_img_base = cv2.imread("depth_map.png") 
            
            # --- Validation & Error Handling ---
            if self.fg_img_base is None or self.bg_img_base is None:
                raise FileNotFoundError("Critical Error: Base assets ('foreground.png' or 'background.jpg') are missing.")
            
            if self.depth_img_base is None:
                print("Warning: 'depth_map.png' not found. Depth-based features (Distortion/Masking) will be disabled.")
                # Fallback: Create a blank depth map to prevent pipeline crash
                self.depth_img_base = np.zeros_like(self.bg_img_base)

            # --- Canvas Standardization ---
            # Resize background and depth map to a standardized resolution (800x600).
            # This ensures pixel-perfect alignment between the RGB background and its corresponding Depth Map.
            target_w, target_h = 800, 600
            self.bg_img_fixed = cv2.resize(self.bg_img_base, (target_w, target_h))
            self.depth_img_fixed = cv2.resize(self.depth_img_base, (target_w, target_h))

            # Placeholder for the dynamically scaled foreground subject
            self.fg_img_current = None

        except Exception as e:
            QMessageBox.critical(self, "Initialization Error", str(e))
            sys.exit(1)

        self.initUI()
        self.update_image()

    def initUI(self):
        """Initialize the PyQt6 Graphical User Interface components."""
        main_widget = QWidget()
        self.setCentralWidget(main_widget)
        layout = QHBoxLayout()
        controls_layout = QVBoxLayout()
        
        # === Control Panel ===
        
        # 1. Lighting Geometry Controls
        controls_layout.addWidget(QLabel("Light Angle (Direction):"))
        self.slider_angle = self.create_slider(0, 360, self.angle)
        controls_layout.addWidget(self.slider_angle)

        controls_layout.addWidget(QLabel("Light Elevation (Length):"))
        self.slider_elev = self.create_slider(10, 85, self.elevation)
        controls_layout.addWidget(self.slider_elev)

        # 2. Shadow Properties
        controls_layout.addWidget(QLabel("Shadow Softness (Gaussian Blur):"))
        self.slider_blur = self.create_slider(1, 100, self.blur_radius)
        controls_layout.addWidget(self.slider_blur)
        
        controls_layout.addWidget(QLabel("Shadow Opacity:"))
        self.slider_opacity = self.create_slider(0, 100, int(self.opacity * 100))
        controls_layout.addWidget(self.slider_opacity)

        # 3. Advanced Depth Integration
        controls_layout.addWidget(QLabel("Surface Displacement Strength:"))
        self.slider_depth = self.create_slider(0, 50, self.depth_strength)
        controls_layout.addWidget(self.slider_depth)

        # 4. Subject Manipulation
        controls_layout.addWidget(QLabel("Subject Scale (%):"))
        self.slider_scale_fg = self.create_slider(10, 100, self.subject_scale)
        controls_layout.addWidget(self.slider_scale_fg)
        
        self.check_show_fg = QCheckBox("Render Subject Layer")
        self.check_show_fg.setChecked(self.show_subject_flag)
        self.check_show_fg.stateChanged.connect(self.update_image)
        self.check_show_fg.setStyleSheet("margin-top: 10px; font-weight: bold;")
        controls_layout.addWidget(self.check_show_fg)

        # 5. Export Action
        btn_save = QPushButton("Save High-Res Output")
        btn_save.clicked.connect(self.save_results)
        btn_save.setStyleSheet("background-color: #28a745; color: white; padding: 15px; margin-top: 20px; font-weight: bold;")
        controls_layout.addWidget(btn_save)
        
        controls_layout.addStretch()
        
        panel = QWidget()
        panel.setLayout(controls_layout)
        panel.setMaximumWidth(320)
        layout.addWidget(panel)

        # === Viewport ===
        self.image_label = QLabel()
        self.image_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.image_label.setStyleSheet("background-color: #2b2b2b; border: 2px solid #555;") 
        layout.addWidget(self.image_label)
        main_widget.setLayout(layout)

    def create_slider(self, min_val, max_val, default):
        """Helper method to instantiate configured QSlider widgets."""
        slider = QSlider(Qt.Orientation.Horizontal)
        slider.setMinimum(min_val)
        slider.setMaximum(max_val)
        slider.setValue(default)
        slider.valueChanged.connect(self.update_image)
        return slider

    def get_shadow_transform(self, h, w, angle_deg, elev_deg):
        
        theta = np.radians(angle_deg) 
        phi = np.radians(elev_deg)
        phi = max(np.radians(5), phi) # Clamp to prevent division by zero at 0 elevation
        
        # Calculate shadow stretch factor based on light elevation (cotangent relationship)
        scale = 1.0 / np.tan(phi) * self.scale_len
        
        # Compute shear vector components
        shift_x = h * scale * np.cos(theta)
        shift_y = h * scale * np.sin(theta)

        # Define source plane (upright rectangle)
        src_pts = np.float32([[0, h], [w, h], [0, 0]])
        # Define destination plane (sheared projection)
        dst_pts = np.float32([[0, h], [w, h], [shift_x, h + shift_y]])
        
        return cv2.getAffineTransform(src_pts, dst_pts)

    def apply_displacement(self, shadow_layer, depth_img, strength):
        
        if strength == 0: return shadow_layer
        h, w = shadow_layer.shape[:2]
        
        # Ensure depth map is single-channel grayscale for intensity reading
        if len(depth_img.shape) == 3:
            depth_gray = cv2.cvtColor(depth_img, cv2.COLOR_BGR2GRAY)
        else:
            depth_gray = depth_img
            
        # Normalize depth values to 0.0 - 1.0 range
        depth_norm = depth_gray.astype(np.float32) / 255.0
        
        # Generate coordinate meshgrids
        map_x, map_y = np.meshgrid(np.arange(w), np.arange(h))
        map_x = map_x.astype(np.float32)
        map_y = map_y.astype(np.float32)
        
        # Calculate Displacement Vector:
        # Higher depth value (brighter/closer) -> Larger negative Y shift (Upwards)
        offset = depth_norm * strength
        map_y = map_y - offset 
        
        # Apply non-linear warping using bicubic interpolation
        displaced_shadow = cv2.remap(shadow_layer, map_x, map_y, cv2.INTER_LINEAR, 
                                     borderMode=cv2.BORDER_CONSTANT, borderValue=(0,0,0,0))
        return displaced_shadow

    def process_shadow(self, fg_h, fg_w, person_x, person_y):
        
        # Retrieve current UI state
        angle = self.slider_angle.value()
        elev = self.slider_elev.value()
        blur_val = self.slider_blur.value()
        if blur_val % 2 == 0: blur_val += 1 # Kernel size must be odd
        depth_str = self.slider_depth.value()
        opacity = self.slider_opacity.value() / 100.0

        bg_h, bg_w = self.bg_img_fixed.shape[:2]

        # Step 1: Alpha Extraction
        alpha_mask = self.fg_img_current[:, :, 3].astype(float)
        
        # Step 2: Distance Fade (Linear Gradient)
        # Fades the shadow from 1.0 (feet) to 0.0 (head/far end) for realism.
        gradient = np.linspace(0.01, 1.0, fg_h).reshape(fg_h, 1)
        gradient = np.tile(gradient, (1, fg_w))
        alpha_faded = (alpha_mask * gradient).astype(np.uint8)

        # Step 3: Projection (Affine)
        M = self.get_shadow_transform(fg_h, fg_w, angle, elev)
        # Translate projection to subject's foot position
        M[0, 2] += person_x
        M[1, 2] += person_y
        warped_alpha = cv2.warpAffine(alpha_faded, M, (bg_w, bg_h))
        
        # Step 4: Depth Distortion (Displacement)
        warped_alpha = self.apply_displacement(warped_alpha, self.depth_img_fixed, depth_str)

        # Step 5: Semantic Masking via HSV Segmentation
        # We use the Depth Map's color encoding to mask out distant objects (Sky).
        if self.depth_img_fixed is not None:
            # Convert Depth Map to HSV Color Space
            hsv_depth = cv2.cvtColor(self.depth_img_fixed, cv2.COLOR_BGR2HSV)
            
            # Define 'Cool' color range (Blue/Purple) which represents Far/Sky in Depth Anything V2 maps.
            lower_cool = np.array([85, 50, 50])   
            upper_cool = np.array([170, 255, 255]) 
            
            # Generate binary mask for the Sky
            sky_mask = cv2.inRange(hsv_depth, lower_cool, upper_cool)
            
            # Invert mask to get the 'Ground' area (Where shadows correspond to physical surfaces)
            ground_mask = cv2.bitwise_not(sky_mask)
            
            # Soften mask edges for blending
            ground_mask = cv2.GaussianBlur(ground_mask, (15, 15), 0)
            ground_mask_norm = ground_mask.astype(float) / 255.0
            
            # Multiply shadow by ground mask (removes shadow from sky)
            warped_alpha = (warped_alpha * ground_mask_norm).astype(np.uint8)

        # Step 6: Softening
        blurred_alpha = cv2.GaussianBlur(warped_alpha, (blur_val, blur_val), 0)
        
        # Final Composition: Create RGBA layer
        shadow_float = np.dstack([blurred_alpha]*3) / 255.0 * opacity
        return shadow_float

    def update_image(self):
        
        # 1. Dynamic Scaling Logic
        # Resizes the subject based on the base high-res image to maintain quality.
        scale_percent = self.slider_scale_fg.value()
        show_fg = self.check_show_fg.isChecked()

        bg_h, bg_w = self.bg_img_fixed.shape[:2]
        base_fg_h, base_fg_w = self.fg_img_base.shape[:2]
        
        target_fg_h = int(bg_h * (scale_percent / 100.0))
        scale_factor = target_fg_h / base_fg_h
        target_fg_w = int(base_fg_w * scale_factor)
        
        self.fg_img_current = cv2.resize(self.fg_img_base, (target_fg_w, target_fg_h))
        fg_h, fg_w = self.fg_img_current.shape[:2]

        # 2. Positioning
        # Center horizontally, place feet at 95% of background height.
        person_x = int((bg_w - fg_w) / 2)
        person_y = int(bg_h * 0.95) - fg_h 

        # 3. Render Shadow Layer
        shadow_float = self.process_shadow(fg_h, fg_w, person_x, person_y)
        
        # 4. Composite Shadow (Multiply Blend Mode)
        comp = self.bg_img_fixed.astype(float)
        comp = comp * (1.0 - shadow_float) 
        
        # 5. Composite Subject Layer (Alpha Over)
        if show_fg:
            fg_alpha = self.fg_img_current[:, :, 3].astype(float) / 255.0
            fg_color = self.fg_img_current[:, :, :3].astype(float)
            
            # Region of Interest (ROI) slicing with boundary checks
            y1, y2 = person_y, person_y + fg_h
            x1, x2 = person_x, person_x + fg_w
            y1_c, y2_c = max(0, y1), min(bg_h, y2)
            x1_c, x2_c = max(0, x1), min(bg_w, x2)
            
            fg_y1 = y1_c - y1
            fg_y2 = fg_y1 + (y2_c - y1_c)
            fg_x1 = x1_c - x1
            fg_x2 = fg_x1 + (x2_c - x1_c)
            
            # Standard Alpha Blending equation: Out = Fg * Alpha + Bg * (1 - Alpha)
            if y2_c > y1_c and x2_c > x1_c:
                alpha_p = np.dstack([fg_alpha[fg_y1:fg_y2, fg_x1:fg_x2]] * 3)
                fg_p = fg_color[fg_y1:fg_y2, fg_x1:fg_x2]
                bg_p = comp[y1_c:y2_c, x1_c:x2_c]
                comp[y1_c:y2_c, x1_c:x2_c] = fg_p * alpha_p + bg_p * (1.0 - alpha_p)

        self.current_result = np.clip(comp, 0, 255).astype(np.uint8)
        self.display_image(self.current_result)

    def display_image(self, img):
        rgb_img = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
        h, w, ch = rgb_img.shape
        q_img = QImage(rgb_img.data, w, h, ch * w, QImage.Format.Format_RGB888)
        self.image_label.setPixmap(QPixmap.fromImage(q_img))

    def save_results(self):
        filename = "final_output_hsv_segmented.png"
        cv2.imwrite(filename, self.current_result)
        QMessageBox.information(self, "Export Successful", f"Image saved as:\n{filename}")

if __name__ == '__main__':
    app = QApplication(sys.argv)
    window = ShadowGenerator()
    window.show()
    sys.exit(app.exec())