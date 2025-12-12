# 🤖 Automatic Plankton Image Analysis System

## Overview

This system automatically analyzes plankton images as they are captured by your camera. Images are processed in real-time using YOLO detection, and results (including annotated images) are stored in a SQLite database.

## 🏗️ Architecture

```
Camera (every 3 sec) → Image Directory → Auto-Analyzer → SQLite Database
                                              ↓
                                    Annotated Images (BLOB)
                                              ↓
                                    Results Viewer (Web UI)
```

## 📦 Components

1. **auto_analyzer.py** - Background service that watches for new images
2. **results_viewer.py** - Web UI to view detection results
3. **SQLite Database** - Stores detections and annotated images
4. **.env file** - Configuration (paths, thresholds, etc.)

---

## 🚀 Quick Start on Raspberry Pi

### Step 1: Edit Configuration

On your Raspberry Pi, create a `.env` file:

```bash
cd ~/plankton-detector
cp .env.example .env
nano .env
```

**Edit these paths to match your setup:**

```bash
# Where your camera saves images
WATCH_DIR=/home/pi/plankton/captures

# Where to save results
RESULTS_DIR=/home/pi/plankton/results

# Detection settings
CONFIDENCE_THRESHOLD=0.25
SAVE_ANNOTATED=true
```

### Step 2: Edit docker-compose.yml

Edit the volume mount to match your camera's image directory:

```bash
nano docker-compose.yml
```

Find this line and change the path:
```yaml
volumes:
  - /home/pi/plankton/captures:/app/watch  # ← EDIT THIS PATH
```

### Step 3: Deploy

```bash
docker-compose up -d
```

This starts:
- **Streamlit UI** on port 8501 (manual uploads)
- **Auto-Analyzer** (background service)

### Step 4: View Results

**Option A: Results Viewer (Recommended)**
```bash
# Run the results viewer
docker run -d \
  -p 8502:8501 \
  -v $(pwd)/results:/app/results \
  plankton-detector:latest \
  streamlit run results_viewer.py --server.port=8501
```

Access at: http://raspberrypi.local:8502

**Option B: Query Database Directly**
```bash
sqlite3 results/detections.db "SELECT * FROM processed_images LIMIT 10;"
```

---

## 📊 Database Schema

### Table: `processed_images`
| Column | Type | Description |
|--------|------|-------------|
| id | INTEGER | Primary key |
| image_path | TEXT | Full path to original image |
| original_filename | TEXT | Filename only |
| processed_at | DATETIME | When image was processed |
| total_detections | INTEGER | Number of plankton detected |
| annotated_image | BLOB | Annotated image with bounding boxes |

### Table: `detections`
| Column | Type | Description |
|--------|------|-------------|
| id | INTEGER | Primary key |
| image_id | INTEGER | Foreign key to processed_images |
| species | TEXT | Detected species name |
| confidence | REAL | Detection confidence (0.0-1.0) |
| bbox_x1, bbox_y1 | REAL | Top-left corner of bounding box |
| bbox_x2, bbox_y2 | REAL | Bottom-right corner of bounding box |

---

## ⚙️ Configuration Options

### Environment Variables

Edit `.env` file on Raspberry Pi:

| Variable | Default | Description |
|----------|---------|-------------|
| `WATCH_DIR` | `/app/watch` | Directory to monitor for new images |
| `RESULTS_DIR` | `/app/results` | Where to save database and results |
| `MODEL_PATH` | `/app/best.pt` | Path to YOLO model file |
| `CONFIDENCE_THRESHOLD` | `0.25` | Minimum confidence for detections |
| `IOU_THRESHOLD` | `0.45` | IoU threshold for NMS |
| `SAVE_ANNOTATED` | `true` | Save annotated images to database |
| `PROCESS_DELAY` | `1.0` | Seconds to wait after file creation |
| `DB_PATH` | `results/detections.db` | Database file path |

### Changing Paths After Deployment

**Method 1: Edit .env file**
```bash
nano .env
# Edit paths
docker-compose restart auto-analyzer
```

**Method 2: Edit docker-compose.yml**
```bash
nano docker-compose.yml
# Edit volume mounts
docker-compose down
docker-compose up -d
```

---

## 🔍 Monitoring

### View Logs

```bash
# Auto-analyzer logs
docker logs -f auto-analyzer

# All services
docker-compose logs -f
```

### Check Processing Status

```bash
# Number of processed images
sqlite3 results/detections.db "SELECT COUNT(*) FROM processed_images;"

# Recent detections
sqlite3 results/detections.db "SELECT * FROM processed_images ORDER BY processed_at DESC LIMIT 5;"

# Species count
sqlite3 results/detections.db "SELECT species, COUNT(*) as count FROM detections GROUP BY species;"
```

---

## 📈 Viewing Results

### Web Interface (results_viewer.py)

Features:
- 📊 Overview dashboard with statistics
- 🖼️ Image gallery with annotated images
- 📈 Time-series charts
- 🔍 Filter by species, date, confidence
- 💾 Export to CSV/JSON

### Programmatic Access

```python
import sqlite3
import pandas as pd

conn = sqlite3.connect('results/detections.db')

# Get all detections
df = pd.read_sql_query("""
    SELECT p.original_filename, d.species, d.confidence
    FROM detections d
    JOIN processed_images p ON d.image_id = p.id
    ORDER BY p.processed_at DESC
""", conn)

print(df)
```

### Extract Annotated Images

```python
import sqlite3
import cv2
import numpy as np

conn = sqlite3.connect('results/detections.db')
cursor = conn.cursor()

# Get annotated image
cursor.execute("SELECT annotated_image FROM processed_images WHERE id = 1")
img_blob = cursor.fetchone()[0]

# Convert BLOB to image
nparr = np.frombuffer(img_blob, np.uint8)
img = cv2.imdecode(nparr, cv2.IMREAD_COLOR)

# Save to file
cv2.imwrite('annotated_output.jpg', img)
```

---

## 🐛 Troubleshooting

### Images Not Being Processed

**Check 1: Is auto-analyzer running?**
```bash
docker ps | grep auto-analyzer
```

**Check 2: Are images in the watch directory?**
```bash
ls -la /home/pi/plankton/captures
```

**Check 3: Check logs for errors**
```bash
docker logs auto-analyzer
```

**Check 4: Verify file permissions**
```bash
# Auto-analyzer needs read access to watch directory
chmod -R 755 /home/pi/plankton/captures
```

### Database Locked Error

```bash
# Stop all services accessing the database
docker-compose down

# Restart
docker-compose up -d
```

### Out of Disk Space

```bash
# Check disk usage
df -h

# Clean old images (optional)
find /home/pi/plankton/captures -type f -mtime +7 -delete

# Compact database
sqlite3 results/detections.db "VACUUM;"
```

### Slow Processing

- Use YOLOv8n (nano) model for faster inference
- Reduce image resolution before saving
- Lower confidence threshold
- Disable annotated image saving: `SAVE_ANNOTATED=false`

---

## 📝 Example Workflow

1. **Camera captures image** → `/home/pi/plankton/captures/img_001.jpg`
2. **Auto-analyzer detects new file** → Waits 1 second
3. **YOLO processes image** → Finds 3 plankton
4. **Results saved to database**:
   - Image record with annotated image (BLOB)
   - 3 detection records with species, confidence, bboxes
5. **View in Results Viewer** → See annotated image and statistics

---

## 🔄 Updating the System

```bash
# Pull latest code
cd ~/plankton-detector
git pull  # if using git

# Rebuild containers
docker-compose build

# Restart services
docker-compose up -d
```

---

## 💡 Tips

1. **Test with a few images first** before running 24/7
2. **Monitor disk space** - annotated images can be large
3. **Backup database regularly**:
   ```bash
   cp results/detections.db results/detections_backup_$(date +%Y%m%d).db
   ```
4. **Use cron to clean old images**:
   ```bash
   # Delete images older than 30 days
   0 2 * * * find /home/pi/plankton/captures -type f -mtime +30 -delete
   ```

---

**Ready to deploy!** 🚀
