#!/usr/bin/env python3
"""
Results Viewer - Streamlit app to view detection results from the database
"""

import streamlit as st
import sqlite3
import pandas as pd
from datetime import datetime, timedelta
import os
from PIL import Image
import io
import cv2
import numpy as np

# Configuration
DB_PATH = os.getenv('DB_PATH', 'results/detections.db')

st.set_page_config(page_title="Plankton Detection Results", layout="wide")
st.title("🔬 Plankton Detection Results Viewer")

# Check if database exists
if not os.path.exists(DB_PATH):
    st.error(f"Database not found at {DB_PATH}")
    st.info("The auto-analyzer will create the database once it processes the first image.")
    st.stop()

# Connect to database
@st.cache_resource
def get_connection():
    return sqlite3.connect(DB_PATH, check_same_thread=False)

conn = get_connection()

# Sidebar filters
st.sidebar.header("Filters")

# Date range filter
date_filter = st.sidebar.selectbox(
    "Time Period",
    ["Last Hour", "Last 24 Hours", "Last 7 Days", "Last 30 Days", "All Time"]
)

# Map filter to SQL
date_mapping = {
    "Last Hour": datetime.now() - timedelta(hours=1),
    "Last 24 Hours": datetime.now() - timedelta(days=1),
    "Last 7 Days": datetime.now() - timedelta(days=7),
    "Last 30 Days": datetime.now() - timedelta(days=30),
    "All Time": datetime.min
}

start_date = date_mapping[date_filter]

# Species filter
species_query = "SELECT DISTINCT species FROM detections ORDER BY species"
all_species = pd.read_sql_query(species_query, conn)['species'].tolist()
selected_species = st.sidebar.multiselect("Species", all_species, default=all_species)

# Confidence threshold
min_confidence = st.sidebar.slider("Minimum Confidence", 0.0, 1.0, 0.0, 0.05)

# Main content tabs
tab1, tab2, tab3, tab4 = st.tabs(["📊 Overview", "🖼️ Images", "📈 Statistics", "💾 Export"])

with tab1:
    st.header("Detection Overview")
    
    # Summary statistics
    col1, col2, col3, col4 = st.columns(4)
    
    # Total images processed
    total_images = pd.read_sql_query(
        "SELECT COUNT(*) as count FROM processed_images WHERE processed_at >= ?",
        conn,
        params=(start_date.isoformat(),)
    )['count'][0]
    col1.metric("Images Processed", total_images)
    
    # Total detections
    total_detections = pd.read_sql_query(
        f"""
        SELECT COUNT(*) as count FROM detections d
        JOIN processed_images p ON d.image_id = p.id
        WHERE p.processed_at >= ? AND d.species IN ({','.join(['?']*len(selected_species))})
        AND d.confidence >= ?
        """,
        conn,
        params=(start_date.isoformat(), *selected_species, min_confidence)
    )['count'][0]
    col2.metric("Total Detections", total_detections)
    
    # Unique species
    unique_species = pd.read_sql_query(
        f"""
        SELECT COUNT(DISTINCT species) as count FROM detections d
        JOIN processed_images p ON d.image_id = p.id
        WHERE p.processed_at >= ? AND d.species IN ({','.join(['?']*len(selected_species))})
        AND d.confidence >= ?
        """,
        conn,
        params=(start_date.isoformat(), *selected_species, min_confidence)
    )['count'][0]
    col3.metric("Unique Species", unique_species)
    
    # Average confidence
    avg_confidence = pd.read_sql_query(
        f"""
        SELECT AVG(confidence) as avg FROM detections d
        JOIN processed_images p ON d.image_id = p.id
        WHERE p.processed_at >= ? AND d.species IN ({','.join(['?']*len(selected_species))})
        AND d.confidence >= ?
        """,
        conn,
        params=(start_date.isoformat(), *selected_species, min_confidence)
    )['avg'][0]
    col4.metric("Avg Confidence", f"{avg_confidence:.2%}" if avg_confidence else "N/A")
    
    # Species distribution
    st.subheader("Species Distribution")
    species_dist = pd.read_sql_query(
        f"""
        SELECT d.species, COUNT(*) as count
        FROM detections d
        JOIN processed_images p ON d.image_id = p.id
        WHERE p.processed_at >= ? AND d.species IN ({','.join(['?']*len(selected_species))})
        AND d.confidence >= ?
        GROUP BY d.species
        ORDER BY count DESC
        """,
        conn,
        params=(start_date.isoformat(), *selected_species, min_confidence)
    )
    
    if not species_dist.empty:
        st.bar_chart(species_dist.set_index('species'))
    else:
        st.info("No detections found with current filters")

with tab2:
    st.header("Processed Images")
    
    # Get images with detections
    images_query = f"""
        SELECT 
            p.id,
            p.original_filename,
            p.processed_at,
            p.total_detections,
            p.annotated_image
        FROM processed_images p
        WHERE p.processed_at >= ?
        AND p.id IN (
            SELECT DISTINCT image_id FROM detections 
            WHERE species IN ({','.join(['?']*len(selected_species))})
            AND confidence >= ?
        )
        ORDER BY p.processed_at DESC
        LIMIT 50
    """
    
    images_df = pd.read_sql_query(
        images_query,
        conn,
        params=(start_date.isoformat(), *selected_species, min_confidence)
    )
    
    if not images_df.empty:
        # Display images in grid
        cols_per_row = 3
        for idx in range(0, len(images_df), cols_per_row):
            cols = st.columns(cols_per_row)
            for col_idx, col in enumerate(cols):
                img_idx = idx + col_idx
                if img_idx < len(images_df):
                    row = images_df.iloc[img_idx]
                    
                    with col:
                        st.subheader(row['original_filename'])
                        
                        # Display annotated image if available
                        if row['annotated_image']:
                            # Convert BLOB to image
                            img_bytes = row['annotated_image']
                            nparr = np.frombuffer(img_bytes, np.uint8)
                            img = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
                            img_rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
                            st.image(img_rgb, use_container_width=True)
                        
                        st.caption(f"Processed: {row['processed_at']}")
                        st.caption(f"Detections: {row['total_detections']}")
                        
                        # Show detections for this image
                        with st.expander("View Detections"):
                            det_query = """
                                SELECT species, confidence, 
                                       bbox_x1, bbox_y1, bbox_x2, bbox_y2
                                FROM detections
                                WHERE image_id = ?
                                ORDER BY confidence DESC
                            """
                            dets = pd.read_sql_query(det_query, conn, params=(row['id'],))
                            st.dataframe(dets, use_container_width=True)
    else:
        st.info("No images found with current filters")

with tab3:
    st.header("Detection Statistics")
    
    # Detections over time
    st.subheader("Detections Over Time")
    time_series = pd.read_sql_query(
        f"""
        SELECT 
            DATE(p.processed_at) as date,
            COUNT(d.id) as detections
        FROM detections d
        JOIN processed_images p ON d.image_id = p.id
        WHERE p.processed_at >= ? AND d.species IN ({','.join(['?']*len(selected_species))})
        AND d.confidence >= ?
        GROUP BY DATE(p.processed_at)
        ORDER BY date
        """,
        conn,
        params=(start_date.isoformat(), *selected_species, min_confidence)
    )
    
    if not time_series.empty:
        st.line_chart(time_series.set_index('date'))
    else:
        st.info("No data available")
    
    # Confidence distribution
    st.subheader("Confidence Score Distribution")
    conf_dist = pd.read_sql_query(
        f"""
        SELECT 
            ROUND(confidence, 1) as confidence_bucket,
            COUNT(*) as count
        FROM detections d
        JOIN processed_images p ON d.image_id = p.id
        WHERE p.processed_at >= ? AND d.species IN ({','.join(['?']*len(selected_species))})
        AND d.confidence >= ?
        GROUP BY confidence_bucket
        ORDER BY confidence_bucket
        """,
        conn,
        params=(start_date.isoformat(), *selected_species, min_confidence)
    )
    
    if not conf_dist.empty:
        st.bar_chart(conf_dist.set_index('confidence_bucket'))

with tab4:
    st.header("Export Data")
    
    # Export options
    export_format = st.selectbox("Export Format", ["CSV", "JSON"])
    
    if st.button("Export Detections"):
        # Get all detections with filters
        export_query = f"""
            SELECT 
                p.original_filename,
                p.processed_at,
                d.species,
                d.confidence,
                d.bbox_x1,
                d.bbox_y1,
                d.bbox_x2,
                d.bbox_y2
            FROM detections d
            JOIN processed_images p ON d.image_id = p.id
            WHERE p.processed_at >= ? AND d.species IN ({','.join(['?']*len(selected_species))})
            AND d.confidence >= ?
            ORDER BY p.processed_at DESC
        """
        
        export_df = pd.read_sql_query(
            export_query,
            conn,
            params=(start_date.isoformat(), *selected_species, min_confidence)
        )
        
        if not export_df.empty:
            if export_format == "CSV":
                csv = export_df.to_csv(index=False)
                st.download_button(
                    "Download CSV",
                    csv,
                    "plankton_detections.csv",
                    "text/csv"
                )
            else:
                json = export_df.to_json(orient='records', indent=2)
                st.download_button(
                    "Download JSON",
                    json,
                    "plankton_detections.json",
                    "application/json"
                )
            
            st.success(f"Ready to download {len(export_df)} detections")
        else:
            st.warning("No data to export with current filters")

# Footer
st.sidebar.markdown("---")
st.sidebar.info(f"Database: {DB_PATH}")
st.sidebar.caption("Auto-refreshing every 30 seconds")

# Auto-refresh
import time
time.sleep(30)
st.rerun()
