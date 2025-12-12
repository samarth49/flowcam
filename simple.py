import torch

# Replace with your .pt file path
pt_file = "best.pt"  # or the path to your uploaded .pt

try:
    # Load the model safely on CPU
    model = torch.load(pt_file, map_location="cpu")
    
    # Check if it's a state dict (weights only) or full model
    if isinstance(model, dict) and "model" in model:
        print("✅ Full YOLO model detected.")
    elif isinstance(model, dict):
        print("⚠ State dict detected. Will need YOLO class to load.")
    else:
        print("✅ Loaded as PyTorch model object.")

    # If using ultralytics YOLO, you can try:
    try:
        from ultralytics import YOLO
        yolomodel = YOLO(pt_file)
        print("✅ YOLO model loaded via ultralytics!")
        print("Class names:", yolomodel.names)
    except Exception as e:
        print("⚠ Could not load via ultralytics:", e)

except RuntimeError as e:
    print("❌ PyTorch compatibility issue:", e)
except Exception as e:
    print("❌ Other error while loading:", e)
