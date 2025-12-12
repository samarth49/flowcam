# 🚀 Quick Deployment Guide for Raspberry Pi

## The Issue

The Docker build on Windows is taking very long and encountering errors. **The best approach is to build directly on your Raspberry Pi** where it's optimized for ARM architecture.

## ✅ Recommended: Deploy Directly to Raspberry Pi

### Step 1: Transfer Files

```bash
# From Windows PowerShell
scp -r d:\TEMP pi@raspberrypi.local:~/plankton-detector
```

### Step 2: SSH into Raspberry Pi

```bash
ssh pi@raspberrypi.local
cd ~/plankton-detector
```

### Step 3: Edit Paths in docker-compose.yml

```bash
nano docker-compose.yml
```

Change line 26 from:
```yaml
- ./test_watch:/app/watch
```

To your camera's directory:
```yaml
- /home/pi/plankton/captures:/app/watch
```

### Step 4: Build and Run

```bash
# This will take 15-20 minutes on Raspberry Pi
docker-compose up -d

# Monitor the build
docker-compose logs -f
```

### Step 5: Verify

```bash
# Check containers are running
docker ps

# Check auto-analyzer logs
docker logs auto-analyzer

# Test by copying an image
cp /path/to/test/image.jpg /home/pi/plankton/captures/

# Check database
sqlite3 results/detections.db "SELECT * FROM processed_images;"
```

---

## 🔧 Configuration

Edit `.env` file to customize:

```bash
nano .env
```

Change these paths to match your setup:
- `WATCH_DIR` - Where camera saves images
- `RESULTS_DIR` - Where to save database
- `CONFIDENCE_THRESHOLD` - Detection sensitivity

---

## 📊 Viewing Results

### Option 1: Results Viewer (Web UI)

```bash
docker run -d \
  -p 8502:8501 \
  -v $(pwd)/results:/app/results \
  -e DB_PATH=/app/results/detections.db \
  plankton-detector:latest \
  streamlit run results_viewer.py --server.port=8501
```

Access at: `http://raspberrypi.local:8502`

### Option 2: Query Database

```bash
# Total images processed
sqlite3 results/detections.db "SELECT COUNT(*) FROM processed_images;"

# Recent detections
sqlite3 results/detections.db "
  SELECT p.original_filename, d.species, d.confidence
  FROM detections d
  JOIN processed_images p ON d.image_id = p.id
  ORDER BY p.processed_at DESC
  LIMIT 10;
"
```

---

## 📝 All Files Are Ready

Everything in `d:\TEMP` is ready to deploy:
- ✅ `auto_analyzer.py` - File watcher service
- ✅ `results_viewer.py` - Results web UI
- ✅ `docker-compose.yml` - Docker configuration
- ✅ `Dockerfile` - Container image
- ✅ `.env` - Configuration file
- ✅ `AUTO_ANALYZER_GUIDE.md` - Complete guide

Just transfer to Raspberry Pi and run `docker-compose up -d`!

---

## 🐛 If You Encounter Issues on Raspberry Pi

1. **Out of memory**: Add swap space
   ```bash
   sudo dphys-swapfile swapoff
   sudo nano /etc/dphys-swapfile  # Set CONF_SWAPSIZE=2048
   sudo dphys-swapfile setup
   sudo dphys-swapfile swapon
   ```

2. **Slow build**: This is normal, takes 15-20 minutes

3. **Permission errors**: 
   ```bash
   chmod -R 755 /home/pi/plankton/captures
   ```

---

**Ready to deploy to Raspberry Pi!** 🍓
