# plankton_app.py
import streamlit as st
import tempfile
import os
import cv2
import numpy as np
from PIL import Image
import time
from ultralytics.nn.tasks import DetectionModel
import torch

# -----------------------------
# Try importing YOLO
# -----------------------------
try:
    from ultralytics import YOLO
except ImportError:
    YOLO = None
    st.error("Ultralytics not installed. Run: pip install ultralytics")
except Exception:
    YOLO = None

# -----------------------------
# Try importing supervision (ByteTrack)
# -----------------------------
try:
    import supervision as sv
    has_supervision = True
except Exception:
    has_supervision = False

from supervision import Detections, ByteTrack

# -----------------------------
# PAGE CONFIG
# -----------------------------
st.set_page_config(page_title="Plankton Detector", layout="wide")
st.title("🐡 Plankton Detector — Image & Video (YOLO + ByteTrack)")

# -----------------------------
# SIDEBAR
# -----------------------------
st.sidebar.header("Settings")
mode = st.sidebar.radio("Choose Mode", ["Image Mode", "Video Mode"])

st.sidebar.subheader("YOLO Model")
model_choice = st.sidebar.selectbox("Model Source", ["Pretrained YOLOv8n", "Upload .pt"])
uploaded_weights = None
if model_choice == "Upload .pt":
    uploaded_weights = st.sidebar.file_uploader("Upload YOLO .pt file", type=["pt"])

conf_thres = st.sidebar.slider("Confidence Threshold", 0.0001, 1.0, 0.15, 0.01)
iou_thres = st.sidebar.slider("IoU Threshold", 0.001, 1.0, 0.25, 0.01)
max_frames = st.sidebar.number_input("Max Frames (video)", min_value=50, value=1000, step=50)

# -----------------------------
# MODEL LOADING
# -----------------------------
@st.cache_resource
def load_model(path=None):
    if YOLO is None:
        raise RuntimeError("Ultralytics not installed.")

    if path:  # user uploaded .pt file
        return YOLO(path)  # ultralytics handles loading safely
    else:
        return YOLO("best.pt")  # default model



weights_path = None
if uploaded_weights:
    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".pt")
    tmp.write(uploaded_weights.read())
    tmp.close()
    weights_path = tmp.name

with st.spinner("Loading YOLO model..."):
    model = load_model(weights_path)
    class_names = model.names
    print(class_names)

# -----------------------------
# HELPERS
# -----------------------------
def extract(preds, conf):
    boxes, scores, classes = [], [], []
    r = preds[0]
    for b, s, c in zip(r.boxes.xyxy.cpu().numpy(), r.boxes.conf.cpu().numpy(), r.boxes.cls.cpu().numpy()):
        if s >= conf:
            boxes.append(b.tolist())
            scores.append(float(s))
            classes.append(int(c))
    return boxes, scores, classes

def draw(frame, boxes, scores=None, classes=None, track_ids=None):
    img = frame.copy()
    for i, b in enumerate(boxes):
        x1, y1, x2, y2 = map(int, b)
        cls_name = class_names[classes[i]] if classes else ""
        label = f"{cls_name} "
        if scores: label += f"{scores[i]:.2f} "
        if track_ids: label += f"ID:{track_ids[i]}"
        cv2.rectangle(img, (x1, y1), (x2, y2), (0,255,0), 2)
        cv2.putText(img, label, (x1, y1-5),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0,255,0), 2)
    return img

# -----------------------------
# IMAGE MODE
# -----------------------------
# IMAGE MODE
if mode == "Image Mode":
    st.header("📸 IMAGE MODE")
    st.write("Upload image → YOLO detects plankton → bounding boxes + count")

    img_file = st.file_uploader("Upload Image", type=["jpg","jpeg","png","avif"])

    if img_file:
        image = Image.open(img_file).convert("RGB")
        st.image(image, caption="Uploaded Image", use_container_width=True)

        if st.button("Run Detection"):
            np_img = np.array(image)

            # ---- YOLO Predict ----
            preds = model.predict(
                np_img,
                conf=conf_thres,
                iou=iou_thres,
                verbose=False
            )[0]

            # Extract detections
            boxes = preds.boxes.xyxy.cpu().numpy()
            scores = preds.boxes.conf.cpu().numpy()
            class_ids = preds.boxes.cls.cpu().numpy().astype(int)

            if len(boxes) == 0:
                st.success("No plankton detected 🎉")
            else:
                # ----- Draw bounding boxes -----
                output = np_img.copy()
                species_count = {}

                for i, box in enumerate(boxes):
                    x1, y1, x2, y2 = map(int, box)
                    cls_id = class_ids[i]
                    cls_name = class_names[cls_id]
                    score = scores[i]

                    # Count species
                    species_count[cls_name] = species_count.get(cls_name, 0) + 1

                    # Draw boxes
                    cv2.rectangle(output, (x1, y1), (x2, y2), (0,255,0), 2)
                    cv2.putText(
                        output,
                        f"{cls_name} {score:.2f}",
                        (x1, y1 - 5),
                        cv2.FONT_HERSHEY_SIMPLEX,
                        0.5, (0,255,0), 2
                    )

                st.image(output, caption="Detections", use_container_width=True)

                # ---- Display count results ----
                st.subheader("🧬 Species Count")
                for sp, num in species_count.items():
                    st.write(f"• **{sp}** : {num}")

                st.success(f"🟦 Total Detected: **{len(boxes)}**")


# -----------------------------
# VIDEO MODE
# -----------------------------
else:
    st.header("🎥 VIDEO MODE")
    st.write("Upload video → YOLO detects every frame → ByteTrack tracks → unique plankton count.")
    video_file = st.file_uploader("Upload Video", type=["mp4","avi","mov"])

    if video_file and st.button("Start Processing"):
        save_path = "uploaded_video.mp4"
        with open(save_path, "wb") as f:
            f.write(video_file.read())

        cap = cv2.VideoCapture(save_path)
        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        fps = cap.get(cv2.CAP_PROP_FPS)
        st.info(f"Video Loaded | {total_frames} frames | {fps:.2f} FPS")

        tracker = ByteTrack() if has_supervision else None
        if tracker:
            st.success("Using ByteTrack (supervision)")
        else:
            st.warning("Supervision not installed → Using fallback tracker")

        unique_ids = set()
        frame_display = st.empty()
        progress = st.progress(0)
        frame_num = 0
        start_t = time.time()

        while cap.isOpened() and frame_num < max_frames:
            ret, frame = cap.read()
            if not ret: break
            frame_num += 1

            preds = model.predict(frame, conf=conf_thres, iou=iou_thres, verbose=False)
            boxes, scores, classes = extract(preds, conf_thres)
            track_ids = []

            if tracker and len(boxes) > 0:
                dets = Detections(xyxy=np.array(boxes), confidence=np.array(scores))
                tracked = tracker.update_with_detections(dets)
                boxes = tracked.xyxy
                scores = tracked.confidence
                track_ids = tracked.tracker_id
                for tid in track_ids:
                    unique_ids.add(tid)

            drawn = draw(frame, boxes, scores, classes, track_ids)
            frame_display.image(drawn[:, :, ::-1], use_container_width=True)
            progress.progress(frame_num / min(total_frames, max_frames))

        cap.release()
        elapsed = time.time() - start_t
        st.success(f"Finished in {elapsed:.1f}s")
        st.success(f"Unique plankton counted: **{len(unique_ids)}**")
        st.balloons()
