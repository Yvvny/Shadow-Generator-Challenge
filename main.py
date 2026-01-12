import sys
import cv2
import numpy as np
from PyQt6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, 
                             QHBoxLayout, QLabel, QSlider, QPushButton, QMessageBox)
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QImage, QPixmap

class ShadowGenerator(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Shadow Generator - Final Submission")
        self.setFixedSize(1200, 800) 

        # Default parameters (Golden Defaults)
        self.angle = 120       
        self.elevation = 75    
        self.blur_radius = 21  
        self.opacity = 0.65     
        self.scale_len = 1.0   
        self.fade_strength = 0.9 # Strength of the distance fade effect (0.0 - 1.0)

        try:
            # Load assets
            # IMREAD_UNCHANGED is crucial to preserve the Alpha channel
            self.fg_img = cv2.imread("foreground.png", cv2.IMREAD_UNCHANGED)
            self.bg_img = cv2.imread("background.jpg")
            
            if self.fg_img is None or self.bg_img is None:
                raise Exception("Missing files! Please ensure foreground.png and background.jpg exist.")

            # 1. Resize background to fixed dimensions
            target_bg_w, target_bg_h = 800, 600
            self.bg_img = cv2.resize(self.bg_img, (target_bg_w, target_bg_h))

            # 2. Smart scaling: Resize subject to 45% of background height
            # This ensures the subject fits perfectly within the scene
            bg_h, bg_w = self.bg_img.shape[:2]
            fg_h, fg_w = self.fg_img.shape[:2]
            scale_factor = (bg_h * 0.45) / fg_h
            new_fg_w = int(fg_w * scale_factor)
            new_fg_h = int(fg_h * scale_factor)
            self.fg_img = cv2.resize(self.fg_img, (new_fg_w, new_fg_h))

        except Exception as e:
            QMessageBox.critical(self, "Error", str(e))
            sys.exit(1)

        self.initUI()
        self.update_image()

    def initUI(self):
        main_widget = QWidget()
        self.setCentralWidget(main_widget)
        layout = QHBoxLayout()

        # === Left Control Panel ===
        controls_layout = QVBoxLayout()
        
        controls_layout.addWidget(QLabel("Light Angle:"))
        self.slider_angle = self.create_slider(0, 360, self.angle)
        controls_layout.addWidget(self.slider_angle)

        controls_layout.addWidget(QLabel("Light Elevation:"))
        self.slider_elev = self.create_slider(10, 85, self.elevation)
        controls_layout.addWidget(self.slider_elev)

        controls_layout.addWidget(QLabel("Shadow Blur:"))
        self.slider_blur = self.create_slider(1, 100, self.blur_radius)
        controls_layout.addWidget(self.slider_blur)
        
        controls_layout.addWidget(QLabel("Opacity:"))
        self.slider_opacity = self.create_slider(0, 100, int(self.opacity * 100))
        controls_layout.addWidget(self.slider_opacity)

        # Distance Fade control for realistic shadow falloff
        controls_layout.addWidget(QLabel("Distance Fade:"))
        self.slider_fade = self.create_slider(0, 100, int(self.fade_strength * 100))
        controls_layout.addWidget(self.slider_fade)

        btn_save = QPushButton("Save Deliverables")
        btn_save.clicked.connect(self.save_results)
        btn_save.setStyleSheet("background-color: #4CAF50; color: white; padding: 15px; margin-top: 20px; font-weight: bold;")
        controls_layout.addWidget(btn_save)
        controls_layout.addStretch()
        
        panel = QWidget()
        panel.setLayout(controls_layout)
        panel.setMaximumWidth(300)
        layout.addWidget(panel)

        # === Right Preview Area ===
        self.image_label = QLabel()
        self.image_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.image_label.setStyleSheet("background-color: #333;") 
        layout.addWidget(self.image_label)

        main_widget.setLayout(layout)

    def create_slider(self, min_val, max_val, default):
        slider = QSlider(Qt.Orientation.Horizontal)
        slider.setMinimum(min_val)
        slider.setMaximum(max_val)
        slider.setValue(default)
        slider.valueChanged.connect(self.update_image)
        return slider

    def get_shadow_transform(self, h, w, angle_deg, elev_deg):
        """
        Calculate the Affine Transformation Matrix to project the shadow
        based on light angle and elevation.
        """
        theta = np.radians(angle_deg) 
        phi = np.radians(elev_deg)
        phi = max(np.radians(5), phi) # Avoid division by zero
        
        # Calculate shadow length scale based on elevation
        scale = 1.0 / np.tan(phi) * self.scale_len
        
        # Calculate shear offsets
        shift_x = h * scale * np.cos(theta)
        shift_y = h * scale * np.sin(theta)

        # Define source points (upright rectangle)
        src_pts = np.float32([[0, h], [w, h], [0, 0]])
        
        # Define destination points (projected shadow)
        dst_pts = np.float32([
            [0, h],                 # Bottom-left (fixed)
            [w, h],                 # Bottom-right (fixed)
            [shift_x, h + shift_y]  # Top-left (projected)
        ])
        
        return cv2.getAffineTransform(src_pts, dst_pts)

    def process_shadow(self):
        angle = self.slider_angle.value()
        elev = self.slider_elev.value()
        blur_val = self.slider_blur.value()
        if blur_val % 2 == 0: blur_val += 1 # Gaussian kernel size must be odd
        opacity = self.slider_opacity.value() / 100.0
        fade_val = self.slider_fade.value() / 100.0 # 0.0 - 1.0

        fg_h, fg_w = self.fg_img.shape[:2]
        bg_h, bg_w = self.bg_img.shape[:2]

        # Center the subject horizontally, place vertically at 45%
        person_x = int((bg_w - fg_w) / 2)
        person_y = int(bg_h * 0.45) 

        # 1. Extract Alpha Channel
        alpha_mask = self.fg_img[:, :, 3].astype(float)

        # === Apply Vertical Gradient (Distance Fade) ===
        # Creates a linear gradient from top to bottom to simulate contact shadow logic.
        # Top of shadow (furthest away) becomes more transparent.
        
        min_alpha = 1.0 - fade_val 
        gradient = np.linspace(min_alpha, 1.0, fg_h).reshape(fg_h, 1) # (Height, 1)
        gradient = np.tile(gradient, (1, fg_w)) # Expand to width
        
        # Apply gradient to alpha channel
        alpha_faded = alpha_mask * gradient
        alpha_faded = alpha_faded.astype(np.uint8)

        # 2. Apply Affine Transformation (Warp)
        M = self.get_shadow_transform(fg_h, fg_w, angle, elev)
        M[0, 2] += person_x
        M[1, 2] += person_y
        
        warped_alpha = cv2.warpAffine(alpha_faded, M, (bg_w, bg_h))
        
        # 3. Apply Gaussian Blur for soft edges
        blurred_alpha = cv2.GaussianBlur(warped_alpha, (blur_val, blur_val), 0)
        
        # 4. Create final shadow layer (Black color + Alpha)
        shadow_float = np.dstack([blurred_alpha]*3) / 255.0 * opacity
        
        return shadow_float, person_x, person_y

    def update_image(self):
        shadow_float, px, py = self.process_shadow()
        
        comp = self.bg_img.astype(float)
        
        # Composite Shadow (Multiply effect: Background gets darker)
        comp = comp * (1.0 - shadow_float)
        
        # Composite Foreground Subject (Standard Alpha Blending)
        fg_h, fg_w = self.fg_img.shape[:2]
        fg_alpha = self.fg_img[:, :, 3].astype(float) / 255.0
        fg_color = self.fg_img[:, :, :3].astype(float)
        
        y1, y2 = py, py + fg_h
        x1, x2 = px, px + fg_w
        
        # Boundary checks to prevent crashing if subject moves out of frame
        bg_h, bg_w = comp.shape[:2]
        y1_c, y2_c = max(0, y1), min(bg_h, y2)
        x1_c, x2_c = max(0, x1), min(bg_w, x2)
        
        fg_y1, fg_y2 = y1_c - y1, y1_c - y1 + (y2_c - y1_c)
        fg_x1, fg_x2 = x1_c - x1, x1_c - x1 + (x2_c - x1_c)
        
        if y2_c > y1_c and x2_c > x1_c:
            alpha_p = np.dstack([fg_alpha[fg_y1:fg_y2, fg_x1:fg_x2]] * 3)
            fg_p = fg_color[fg_y1:fg_y2, fg_x1:fg_x2]
            bg_p = comp[y1_c:y2_c, x1_c:x2_c]
            
            # Final blend: Foreground * Alpha + Background * (1 - Alpha)
            comp[y1_c:y2_c, x1_c:x2_c] = fg_p * alpha_p + bg_p * (1.0 - alpha_p)

        self.current_result = np.clip(comp, 0, 255).astype(np.uint8)
        self.display_image(self.current_result)

    def display_image(self, img):
        # Convert BGR (OpenCV) to RGB (Qt)
        rgb_img = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
        h, w, ch = rgb_img.shape
        q_img = QImage(rgb_img.data, w, h, ch * w, QImage.Format.Format_RGB888)
        self.image_label.setPixmap(QPixmap.fromImage(q_img))

    def save_results(self):
        if hasattr(self, 'current_result'):
            # 1. Save final composite
            cv2.imwrite("composite.png", self.current_result)
            
            # 2. Save shadow_only.png (Debug Requirement)
            shadow_float, _, _ = self.process_shadow()
            debug_shadow = (shadow_float * 255).astype(np.uint8)
            cv2.imwrite("shadow_only.png", debug_shadow)
            
            # 3. Save mask_debug.png (Debug Requirement)
            mask_debug = self.fg_img[:, :, 3]
            cv2.imwrite("mask_debug.png", mask_debug)
            
            QMessageBox.information(self, "Success", "All files saved:\n1. composite.png\n2. shadow_only.png\n3. mask_debug.png")

if __name__ == '__main__':
    app = QApplication(sys.argv)
    window = ShadowGenerator()
    window.show()
    sys.exit(app.exec())