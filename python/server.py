"""
============================================================
FLASK API SERVER - Smart Greenhouse IoT Dashboard Backend
============================================================
REST API server yang menyediakan data sensor real-time dan
hasil prediksi LSTM untuk web dashboard.

Endpoints:
  GET /api/sensor-data   -> Data sensor terbaru
  GET /api/history       -> Data historis (100 terakhir)
  GET /api/predictions   -> Hasil prediksi LSTM
  GET /api/status        -> Status sistem

Penggunaan:
  python server.py                  # Normal mode (butuh CSV)
  python server.py --demo           # Demo mode (auto-generate data)
  python server.py --port 5000      # Custom port
============================================================
"""

import os
import sys
import json
import math
import random
import argparse
import threading
import time
from datetime import datetime

from flask import Flask, jsonify, request, send_from_directory
from flask_cors import CORS

# Add parent dir for imports
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import pandas as pd
import numpy as np

try:
    from lstm_model import GreenhouseLSTM, SENSOR_COLUMNS
except ImportError:
    SENSOR_COLUMNS = [
        "temperature", "humidity", "soilMoisture",
        "lightIntensity", "phLevel", "waterLevel"
    ]

# ============================================================
# KONFIGURASI
# ============================================================
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CSV_FILE = os.path.join(BASE_DIR, "sensor_data.csv")
DASHBOARD_DIR = os.path.join(os.path.dirname(BASE_DIR), "dashboard")

app = Flask(__name__, static_folder=DASHBOARD_DIR)
CORS(app)

# Global state
demo_mode = False
demo_data_buffer = []
demo_step = 0
lstm_model = None


# ============================================================
# DEMO DATA GENERATOR
# ============================================================
def generate_demo_point(step):
    """Generate satu data point simulasi real-time."""
    hour = (step / 30) % 24  # ~1 menit per data = 30 data per jam simulasi

    # Pola suhu harian
    base_temp = 27 + 8 * math.sin((hour - 6) * math.pi / 12)
    temp = base_temp + random.uniform(-1.5, 1.5)

    # Kelembaban (inverse suhu)
    humidity = 80 - (temp - 20) * 2 + random.uniform(-3, 3)
    humidity = max(20, min(95, humidity))

    # Soil moisture
    soil_base = 70 - (step % 200) * 0.2
    soil = max(15, soil_base + random.uniform(-3, 3))

    # Cahaya
    if 6 <= hour <= 18:
        light = 50 + 40 * math.sin((hour - 6) * math.pi / 12)
    else:
        light = 5
    light = max(0, min(100, light + random.uniform(-5, 5)))

    # pH
    ph = 6.5 + random.uniform(-0.5, 0.5)

    # Water level
    water_base = 80 - (step % 300) * 0.15
    water = max(10, water_base + random.uniform(-2, 2))

    # Status
    danger = (temp > 35 or temp < 15 or humidity < 25 or
              soil < 25 or ph < 5.5 or ph > 7.5 or water < 20)
    warning = (temp > 30 or temp < 20 or humidity < 35 or
               soil < 35 or light < 15 or water < 35)

    status = "DANGER" if danger else ("WARNING" if warning else "OK")

    return {
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "temperature": round(temp, 1),
        "humidity": round(humidity, 1),
        "soilMoisture": round(soil, 1),
        "lightIntensity": round(light, 1),
        "phLevel": round(ph, 2),
        "waterLevel": round(water, 1),
        "status": status
    }


def demo_data_thread():
    """Thread untuk generate data demo secara berkala."""
    global demo_step, demo_data_buffer
    while True:
        point = generate_demo_point(demo_step)
        demo_data_buffer.append(point)
        # Batasi buffer
        if len(demo_data_buffer) > 500:
            demo_data_buffer = demo_data_buffer[-300:]
        demo_step += 1
        time.sleep(2)


# ============================================================
# API ROUTES
# ============================================================

@app.route("/")
def serve_dashboard():
    """Serve dashboard HTML."""
    return send_from_directory(DASHBOARD_DIR, "index.html")


@app.route("/<path:filename>")
def serve_static(filename):
    """Serve static files (CSS, JS)."""
    return send_from_directory(DASHBOARD_DIR, filename)


@app.route("/api/sensor-data")
def get_sensor_data():
    """
    GET /api/sensor-data
    
    Mengembalikan data sensor terbaru.
    Response:
    {
      "success": true,
      "data": { ... sensor values ... },
      "mode": "demo" | "csv"
    }
    """
    try:
        if demo_mode and demo_data_buffer:
            data = demo_data_buffer[-1]
            return jsonify({"success": True, "data": data, "mode": "demo"})

        if os.path.exists(CSV_FILE):
            df = pd.read_csv(CSV_FILE)
            if len(df) > 0:
                last_row = df.iloc[-1].to_dict()
                # Clean NaN values
                for key, val in last_row.items():
                    if isinstance(val, float) and (np.isnan(val) or np.isinf(val)):
                        last_row[key] = 0
                return jsonify({"success": True, "data": last_row, "mode": "csv"})

        return jsonify({"success": False, "error": "No data available"})

    except Exception as e:
        return jsonify({"success": False, "error": str(e)})


@app.route("/api/history")
def get_history():
    """
    GET /api/history?limit=100
    
    Mengembalikan data historis sensor.
    """
    try:
        limit = request.args.get("limit", 100, type=int)

        if demo_mode and demo_data_buffer:
            data = demo_data_buffer[-limit:]
            return jsonify({"success": True, "data": data, "count": len(data), "mode": "demo"})

        if os.path.exists(CSV_FILE):
            df = pd.read_csv(CSV_FILE)
            df = df.tail(limit)
            # Clean NaN/Inf
            df = df.fillna(0)
            data = df.to_dict(orient="records")
            return jsonify({"success": True, "data": data, "count": len(data), "mode": "csv"})

        return jsonify({"success": False, "error": "No data available"})

    except Exception as e:
        return jsonify({"success": False, "error": str(e)})


@app.route("/api/predictions")
def get_predictions():
    """
    GET /api/predictions?steps=5
    
    Mengembalikan prediksi LSTM untuk N langkah ke depan.
    """
    global lstm_model

    try:
        steps = request.args.get("steps", 5, type=int)

        # Coba gunakan model LSTM jika tersedia
        if lstm_model and lstm_model.is_trained:
            if demo_mode and len(demo_data_buffer) >= 10:
                recent = pd.DataFrame(demo_data_buffer[-20:])
                predictions = lstm_model.predict_next(recent, steps=steps)
                if predictions:
                    return jsonify({
                        "success": True,
                        "predictions": predictions,
                        "model": "LSTM",
                        "mode": "demo"
                    })

            elif os.path.exists(CSV_FILE):
                predictions = lstm_model.predict_from_csv(steps=steps)
                if predictions:
                    return jsonify({
                        "success": True,
                        "predictions": predictions,
                        "model": "LSTM",
                        "mode": "csv"
                    })

        # Fallback: prediksi sederhana berdasarkan trend
        predictions = generate_simple_predictions(steps)
        return jsonify({
            "success": True,
            "predictions": predictions,
            "model": "trend-based",
            "mode": "demo" if demo_mode else "csv"
        })

    except Exception as e:
        return jsonify({"success": False, "error": str(e)})


def generate_simple_predictions(steps=5):
    """Prediksi sederhana berdasarkan rata-rata + noise (fallback)."""
    predictions = []

    if demo_mode and len(demo_data_buffer) >= 5:
        recent = demo_data_buffer[-10:]
    elif os.path.exists(CSV_FILE):
        df = pd.read_csv(CSV_FILE).tail(10)
        recent = df.to_dict(orient="records")
    else:
        recent = [generate_demo_point(i) for i in range(10)]

    # Hitung rata-rata
    avg = {}
    for col in SENSOR_COLUMNS:
        vals = [r.get(col, 0) for r in recent if col in r]
        avg[col] = sum(vals) / max(len(vals), 1)

    for step in range(steps):
        pred = {"step": step + 1}
        for col in SENSOR_COLUMNS:
            noise = random.uniform(-2, 2)
            pred[col] = round(avg[col] + noise * (step + 1) * 0.3, 2)
        predictions.append(pred)

    return predictions


@app.route("/api/status")
def get_status():
    """
    GET /api/status
    
    Status sistem server.
    """
    csv_exists = os.path.exists(CSV_FILE)
    csv_rows = 0
    if csv_exists:
        try:
            df = pd.read_csv(CSV_FILE)
            csv_rows = len(df)
        except Exception:
            pass

    model_exists = lstm_model is not None and lstm_model.is_trained

    return jsonify({
        "success": True,
        "server": "running",
        "demo_mode": demo_mode,
        "csv_file": csv_exists,
        "csv_rows": csv_rows,
        "lstm_model": model_exists,
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    })


# ============================================================
# MAIN
# ============================================================
if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Smart Greenhouse IoT - Flask API Server"
    )
    parser.add_argument("--port", type=int, default=5000, help="Port server (default: 5000)")
    parser.add_argument("--demo", action="store_true", help="Jalankan dalam demo mode")
    parser.add_argument("--no-model", action="store_true", help="Jangan load LSTM model")

    args = parser.parse_args()
    demo_mode = args.demo

    print("=" * 50)
    print("  SMART GREENHOUSE IoT - API SERVER")
    print("=" * 50)
    print()

    # Demo mode
    if demo_mode:
        print("[MODE] Demo mode aktif - generating data simulasi")
        # Pre-populate buffer
        for i in range(50):
            demo_data_buffer.append(generate_demo_point(i))
        demo_step = 50
        # Start background thread
        t = threading.Thread(target=demo_data_thread, daemon=True)
        t.start()
        print("[OK] Demo data generator started")

    # Load LSTM model
    if not args.no_model:
        try:
            lstm_model = GreenhouseLSTM()
            if lstm_model.load_trained_model():
                print("[OK] LSTM model loaded successfully")
            else:
                print("[WARN] LSTM model not found - using trend-based predictions")
                lstm_model = None
        except Exception as e:
            print(f"[WARN] Could not load LSTM model: {e}")
            lstm_model = None

    print()
    print(f"[INFO] Dashboard: http://localhost:{args.port}")
    print(f"[INFO] API Base : http://localhost:{args.port}/api")
    print(f"[INFO] Endpoints:")
    print(f"  GET /api/sensor-data  - Data sensor terbaru")
    print(f"  GET /api/history      - Data historis")
    print(f"  GET /api/predictions  - Prediksi LSTM")
    print(f"  GET /api/status       - Status sistem")
    print()

    app.run(host="0.0.0.0", port=args.port, debug=False)
