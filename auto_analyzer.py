#!/usr/bin/env python3
"""
Automatic Plankton Image Analyzer
Monitors a directory for new images and automatically processes them with YOLO detection.
Results and annotated images are stored in SQLite database.
"""

import os
import sys
import time
import logging
from pathlib import Path
from datetime import datetime
import sqlite3
import base64
from io import BytesIO

import cv2
import numpy as np
from PIL import Image
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler
from ultralytics import YOLO

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('auto_analyzer.log'),
        logging.StreamHandler(sys.stdout)
    ]
)
logger = logging.getLogger(__name__)

# Configuration from environment variables
WATCH_DIR = os.getenv('WATCH_DIR', '/app/watch')
RESULTS_DIR = os.getenv('RESULTS_DIR', '/app/results')
MODEL_PATH = os.getenv('MODEL_PATH', 'best.pt')
CONFIDENCE_THRESHOLD = float(os.getenv('CONFIDENCE_THRESHOLD', '0.25'))
IOU_THRESHOLD = float(os.getenv('IOU_THRESHOLD', '0.45'))
DB_PATH = os.getenv('DB_PATH', os.path.join(RESULTS_DIR, 'detections.db'))
SAVE_ANNOTATED = os.getenv('SAVE_ANNOTATED', 'true').lower() == 'true'
PROCESS_DELAY = float(os.getenv('PROCESS_DELAY', '1.0'))  # Wait time after file creation

# Ensure directories exist
os.makedirs(WATCH_DIR, exist_ok=True)
os.makedirs(RESULTS_DIR, exist_ok=True)
os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)


class Database:
    """SQLite database handler for storing detection results and annotated images."""
    
    def __init__(self, db_path):
        self.db_path = db_path
        self.init_database()
    
    def init_database(self):
        """Initialize database schema."""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        # Table for processed images
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS processed_images (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                image_path TEXT UNIQUE NOT NULL,
                original_filename TEXT NOT NULL,
                processed_at DATETIME NOT NULL,
                total_detections INTEGER DEFAULT 0,
                annotated_image BLOB
            )
        ''')
        
        # Table for individual detections
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS detections (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                image_id INTEGER NOT NULL,
                species TEXT NOT NULL,
                confidence REAL NOT NULL,
                bbox_x1 REAL NOT NULL,
                bbox_y1 REAL NOT NULL,
                bbox_x2 REAL NOT NULL,
                bbox_y2 REAL NOT NULL,
                FOREIGN KEY (image_id) REFERENCES processed_images(id)
            )
        ''')
        
        # Create indexes for faster queries
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_image_path ON processed_images(image_path)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_processed_at ON processed_images(processed_at)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_species ON detections(species)')
        
        conn.commit()
        conn.close()
        logger.info(f"Database initialized at {self.db_path}")
    
    def is_processed(self, image_path):
        """Check if image has already been processed."""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute('SELECT id FROM processed_images WHERE image_path = ?', (image_path,))
        result = cursor.fetchone()
        conn.close()
        return result is not None
    
    def save_results(self, image_path, detections, annotated_image=None):
        """Save detection results and annotated image to database."""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        try:
            # Convert annotated image to bytes if provided
            annotated_blob = None
            if annotated_image is not None and SAVE_ANNOTATED:
                # Convert numpy array to bytes
                success, buffer = cv2.imencode('.jpg', annotated_image)
                if success:
                    annotated_blob = buffer.tobytes()
            
            # Insert processed image record
            cursor.execute('''
                INSERT INTO processed_images 
                (image_path, original_filename, processed_at, total_detections, annotated_image)
                VALUES (?, ?, ?, ?, ?)
            ''', (
                image_path,
                os.path.basename(image_path),
                datetime.now().isoformat(),
                len(detections),
                annotated_blob
            ))
            
            image_id = cursor.lastrowid
            
            # Insert individual detections
            for det in detections:
                cursor.execute('''
                    INSERT INTO detections 
                    (image_id, species, confidence, bbox_x1, bbox_y1, bbox_x2, bbox_y2)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                ''', (
                    image_id,
                    det['species'],
                    det['confidence'],
                    det['bbox'][0],
                    det['bbox'][1],
                    det['bbox'][2],
                    det['bbox'][3]
                ))
            
            conn.commit()
            logger.info(f"Saved {len(detections)} detections for {os.path.basename(image_path)}")
            
        except Exception as e:
            conn.rollback()
            logger.error(f"Database error: {e}")
            raise
        finally:
            conn.close()


class PlanktonAnalyzer:
    """YOLO-based plankton detection analyzer."""
    
    def __init__(self, model_path, confidence_threshold, iou_threshold):
        self.confidence_threshold = confidence_threshold
        self.iou_threshold = iou_threshold
        logger.info(f"Loading YOLO model from {model_path}...")
        self.model = YOLO(model_path)
        self.class_names = self.model.names
        logger.info(f"Model loaded. Classes: {self.class_names}")
    
    def analyze_image(self, image_path):
        """Analyze image and return detections."""
        try:
            # Read image
            image = cv2.imread(image_path)
            if image is None:
                logger.error(f"Failed to read image: {image_path}")
                return None, None
            
            # Run YOLO detection
            results = self.model.predict(
                image,
                conf=self.confidence_threshold,
                iou=self.iou_threshold,
                verbose=False
            )[0]
            
            # Extract detections
            detections = []
            boxes = results.boxes.xyxy.cpu().numpy()
            scores = results.boxes.conf.cpu().numpy()
            class_ids = results.boxes.cls.cpu().numpy().astype(int)
            
            for i, box in enumerate(boxes):
                detections.append({
                    'species': self.class_names[class_ids[i]],
                    'confidence': float(scores[i]),
                    'bbox': box.tolist()
                })
            
            # Create annotated image
            annotated_image = self._draw_detections(image.copy(), detections)
            
            return detections, annotated_image
            
        except Exception as e:
            logger.error(f"Error analyzing {image_path}: {e}")
            return None, None
    
    def _draw_detections(self, image, detections):
        """Draw bounding boxes and labels on image."""
        for det in detections:
            x1, y1, x2, y2 = map(int, det['bbox'])
            species = det['species']
            confidence = det['confidence']
            
            # Draw bounding box
            cv2.rectangle(image, (x1, y1), (x2, y2), (0, 255, 0), 2)
            
            # Draw label with background
            label = f"{species} {confidence:.2f}"
            (label_width, label_height), baseline = cv2.getTextSize(
                label, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 2
            )
            
            cv2.rectangle(
                image,
                (x1, y1 - label_height - baseline - 5),
                (x1 + label_width, y1),
                (0, 255, 0),
                -1
            )
            
            cv2.putText(
                image,
                label,
                (x1, y1 - baseline - 5),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.5,
                (0, 0, 0),
                2
            )
        
        return image


class ImageHandler(FileSystemEventHandler):
    """Handles file system events for new images."""
    
    def __init__(self, analyzer, database, processed_files):
        self.analyzer = analyzer
        self.database = database
        self.processed_files = processed_files
    
    def on_created(self, event):
        """Called when a new file is created."""
        if event.is_directory:
            return
        
        file_path = event.src_path
        
        # Check if it's an image file
        if not file_path.lower().endswith(('.jpg', '.jpeg', '.png', '.bmp', '.tiff')):
            return
        
        # Avoid processing the same file multiple times
        if file_path in self.processed_files:
            return
        
        logger.info(f"New image detected: {os.path.basename(file_path)}")
        
        # Wait for file to be fully written
        time.sleep(PROCESS_DELAY)
        
        # Process the image
        self.process_image(file_path)
    
    def process_image(self, image_path):
        """Process a single image."""
        try:
            # Check if already processed in database
            if self.database.is_processed(image_path):
                logger.info(f"Skipping already processed image: {os.path.basename(image_path)}")
                self.processed_files.add(image_path)
                return
            
            # Analyze image
            logger.info(f"Analyzing {os.path.basename(image_path)}...")
            detections, annotated_image = self.analyzer.analyze_image(image_path)
            
            if detections is None:
                logger.error(f"Failed to analyze {image_path}")
                return
            
            # Save results to database
            self.database.save_results(image_path, detections, annotated_image)
            
            # Mark as processed
            self.processed_files.add(image_path)
            
            # Log summary
            species_count = {}
            for det in detections:
                species = det['species']
                species_count[species] = species_count.get(species, 0) + 1
            
            logger.info(f"✓ Processed {os.path.basename(image_path)}: {len(detections)} detections")
            for species, count in species_count.items():
                logger.info(f"  - {species}: {count}")
            
        except Exception as e:
            logger.error(f"Error processing {image_path}: {e}", exc_info=True)


def main():
    """Main function to start the file watcher."""
    logger.info("=" * 60)
    logger.info("Automatic Plankton Image Analyzer Starting...")
    logger.info("=" * 60)
    logger.info(f"Watch Directory: {WATCH_DIR}")
    logger.info(f"Results Directory: {RESULTS_DIR}")
    logger.info(f"Model Path: {MODEL_PATH}")
    logger.info(f"Database Path: {DB_PATH}")
    logger.info(f"Confidence Threshold: {CONFIDENCE_THRESHOLD}")
    logger.info(f"IoU Threshold: {IOU_THRESHOLD}")
    logger.info(f"Save Annotated Images: {SAVE_ANNOTATED}")
    logger.info("=" * 60)
    
    # Initialize components
    database = Database(DB_PATH)
    analyzer = PlanktonAnalyzer(MODEL_PATH, CONFIDENCE_THRESHOLD, IOU_THRESHOLD)
    
    # Track processed files in memory to avoid duplicates
    processed_files = set()
    
    # Process existing images in watch directory
    logger.info("Processing existing images in watch directory...")
    existing_images = list(Path(WATCH_DIR).glob('*.[jJ][pP][gG]'))
    existing_images.extend(Path(WATCH_DIR).glob('*.[jJ][pP][eE][gG]'))
    existing_images.extend(Path(WATCH_DIR).glob('*.[pP][nN][gG]'))
    
    for img_path in existing_images:
        img_path_str = str(img_path)
        if not database.is_processed(img_path_str):
            handler = ImageHandler(analyzer, database, processed_files)
            handler.process_image(img_path_str)
    
    logger.info(f"Processed {len(processed_files)} existing images")
    
    # Start watching for new images
    event_handler = ImageHandler(analyzer, database, processed_files)
    observer = Observer()
    observer.schedule(event_handler, WATCH_DIR, recursive=False)
    observer.start()
    
    logger.info(f"👁️  Watching {WATCH_DIR} for new images...")
    logger.info("Press Ctrl+C to stop")
    
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        logger.info("Stopping file watcher...")
        observer.stop()
    
    observer.join()
    logger.info("File watcher stopped")


if __name__ == "__main__":
    main()
