# Realistic Shadow Generator 🌑

A Python desktop application that generates realistic, real-time shadows for 2D subjects using **OpenCV** and **PyQt6**. This project was developed as a submission for the Developer Mini Challenge.

## 🚀 Key Features

* **Interactive Light Control**: Real-time adjustment of Light Angle (0-360°) and Elevation (10-85°).
* **Physics-Based Projection**: Utilizes **Affine Transformations** to project 2D silhouettes onto a ground plane based on trigonometric calculations.
* **Realistic Contact Shadows**: Implemented a **Vertical Gradient Alpha Mask** to simulate light attenuation—shadows are sharp/dark at the feet and fade out with distance.
* **Soft Shadow Falloff**: Applies Gaussian Blur to simulate light diffusion.
* **Smart Compositing**: Correctly handles Z-order layering (Subject > Shadow > Background) using alpha blending.

## 🛠️ Tech Stack

* **Python 3.x**
* **OpenCV (cv2)**: For matrix transformations, image processing, and compositing.
* **NumPy**: For high-performance matrix operations.
* **PyQt6**: For the graphical user interface (GUI).

## 📦 Installation & Usage

1.  **Clone the repository** (or unzip the project folder):
    ```bash
    git clone [https://github.com/Yvvny/Shadow-Generator-Challenge.git](https://github.com/Yvvny/Shadow-Generator-Challenge.git)
    cd Shadow-Generator-Challenge
    ```

2.  **Install dependencies**:
    ```bash
    pip install -r requirements.txt
    ```
    *(Dependencies: `opencv-python`, `numpy`, `PyQt6`)*

3.  **Run the application**:
    ```bash
    python3 main.py
    ```

4.  **How to use**:
    * Use the sliders on the left panel to adjust lighting and shadow properties.
    * Click **"Save Deliverables"** to generate the required output files.

## 🧠 Technical Implementation Details

### 1. Shadow Projection (The Math)
Instead of a simple skew, I calculated an **Affine Transformation Matrix** to map the subject's upright triangle to a projected "floor" triangle.
* **Logic**: `shadow_length = height / tan(elevation)`
* **Shear**: `x_offset = shadow_length * cos(angle)`

### 2. Distance Fade (Contact Shadow)
To meet the requirement *"Opacity decreases with distance"*, I implemented a gradient mask on the alpha channel **before** warping the shadow.
* **Process**: Created a linear gradient from `alpha=min_val` (top/head) to `alpha=1.0` (bottom/feet).
* **Result**: When the shadow is projected, the "head" of the shadow (furthest from the subject) naturally appears fainter, mimicking real-world physics.

### 3. Bonus: Depth Map Consideration
*Note regarding the "Bonus Mode" requirement:*
The current implementation uses a planar projection (assuming a flat ground). Since a **Depth Map** was not provided in the source assets, I focused on perfecting the 2D planar logic.
**If a Depth Map were provided**, I would implement **Displacement Mapping** using `cv2.remap` to offset shadow pixels based on the depth value, allowing the shadow to "bend" over 3D objects like the car.

## 📂 Deliverables Generated

When you click "Save Deliverables", the app generates:
* `composite.png`: The final high-quality result.
* `shadow_only.png`: Debug layer showing only the projected shadow.
* `mask_debug.png`: The alpha channel of the subject.

---
*Submitted by Rui Yang*
