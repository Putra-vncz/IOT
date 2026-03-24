"""
============================================================
DATA COLLECTOR - Smart Greenhouse IoT
============================================================
Membaca data sensor dari ESP32 via Serial port dan menyimpan
ke file CSV untuk training LSTM model.

Penggunaan:
  python data_collector.py              # Auto-detect port
  python data_collector.py --port COM3  # Manual port
  python data_collector.py --demo       # Demo mode (tanpa ESP32)

Output: sensor_data.csv
============================================================
"""

import serial
import json
import csv
import os
import sys
import time
import random
import argparse
from datetime import datetime


# ============================================================
# KONFIGURASI
# ============================================================
CSV_FILE = os.path.join(os.path.dirname(__file__), "sensor_data.csv")
BAUD_RATE = 115200
CSV_HEADERS = [
    "timestamp", "temperature", "humidity", "soilMoisture",
    "lightIntensity", "phLevel", "waterLevel", "status"
]


# ============================================================
# SERIAL DATA COLLECTOR
# ============================================================
class DataCollector:
    """Mengumpulkan data sensor dari ESP32 via Serial."""

    def __init__(self, port=None, baud_rate=BAUD_RATE):
        self.port = port
        self.baud_rate = baud_rate
        self.serial_conn = None
        self.data_buffer = []

    def auto_detect_port(self):
        """Deteksi otomatis port serial ESP32."""
        import serial.tools.list_ports
        ports = serial.tools.list_ports.comports()

        print("[INFO] Port serial yang tersedia:")
        for p in ports:
            print(f"  - {p.device}: {p.description}")

        # Cari port ESP32 (biasanya CP2102 atau CH340)
        esp_keywords = ["CP210", "CH340", "USB", "UART", "Silicon Labs"]
        for p in ports:
            for keyword in esp_keywords:
                if keyword.lower() in p.description.lower():
                    print(f"\n[INFO] ESP32 terdeteksi di: {p.device}")
                    return p.device

        if ports:
            print(f"\n[WARN] ESP32 tidak terdeteksi. Menggunakan: {ports[0].device}")
            return ports[0].device

        return None

    def connect(self):
        """Hubungkan ke Serial port."""
        if not self.port:
            self.port = self.auto_detect_port()

        if not self.port:
            print("[ERROR] Tidak ada port serial ditemukan!")
            print("[TIP] Pastikan ESP32 terhubung via USB atau gunakan --demo")
            return False

        try:
            self.serial_conn = serial.Serial(self.port, self.baud_rate, timeout=2)
            time.sleep(2)  # Tunggu ESP32 reset
            print(f"[OK] Terhubung ke {self.port} @ {self.baud_rate} baud")
            return True
        except serial.SerialException as e:
            print(f"[ERROR] Gagal terhubung ke {self.port}: {e}")
            return False

    def init_csv(self):
        """Inisialisasi file CSV jika belum ada."""
        if not os.path.exists(CSV_FILE):
            with open(CSV_FILE, "w", newline="", encoding="utf-8") as f:
                writer = csv.writer(f)
                writer.writerow(CSV_HEADERS)
            print(f"[OK] File CSV dibuat: {CSV_FILE}")
        else:
            print(f"[OK] Melanjutkan ke file CSV: {CSV_FILE}")

    def parse_json_line(self, line):
        """Parse satu baris JSON dari Serial."""
        try:
            line = line.strip()
            if line.startswith("{") and line.endswith("}"):
                data = json.loads(line)
                return data
        except json.JSONDecodeError:
            pass
        return None

    def save_to_csv(self, data):
        """Simpan data sensor ke CSV."""
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        row = [
            timestamp,
            data.get("temperature", 0),
            data.get("humidity", 0),
            data.get("soilMoisture", 0),
            data.get("lightIntensity", 0),
            data.get("phLevel", 0),
            data.get("waterLevel", 0),
            data.get("status", "UNKNOWN"),
        ]

        with open(CSV_FILE, "a", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(row)

        self.data_buffer.append(data)
        # Batasi buffer di memory
        if len(self.data_buffer) > 1000:
            self.data_buffer = self.data_buffer[-500:]

        return row

    def collect(self):
        """Loop utama pengumpulan data dari Serial."""
        self.init_csv()

        if not self.connect():
            return

        print("\n[INFO] Mulai mengumpulkan data... (Ctrl+C untuk berhenti)\n")
        count = 0

        try:
            while True:
                if self.serial_conn.in_waiting > 0:
                    line = self.serial_conn.readline().decode("utf-8", errors="ignore")
                    data = self.parse_json_line(line)

                    if data:
                        count += 1
                        row = self.save_to_csv(data)
                        temp = data.get("temperature", "-")
                        hum = data.get("humidity", "-")
                        status = data.get("status", "-")
                        print(
                            f"  [{count:04d}] {row[0]} | "
                            f"T:{temp}°C H:{hum}% | "
                            f"Status: {status}"
                        )
                    else:
                        # Pesan info/debug dari ESP32
                        line = line.strip()
                        if line:
                            print(f"  [ESP32] {line}")

        except KeyboardInterrupt:
            print(f"\n\n[INFO] Pengumpulan data dihentikan.")
            print(f"[INFO] Total data terkumpul: {count}")
            print(f"[INFO] File: {CSV_FILE}")

        finally:
            if self.serial_conn:
                self.serial_conn.close()


# ============================================================
# DEMO MODE - Generate Data Simulasi
# ============================================================
def generate_demo_data(count=500):
    """
    Generate data simulasi untuk testing tanpa ESP32.

    Mensimulasikan pola harian greenhouse:
    - Suhu naik di siang hari, turun di malam hari
    - Kelembaban berbanding terbalik dengan suhu
    - Soil moisture menurun perlahan (perlu penyiraman)
    - Light mengikuti pola siang-malam
    """
    print(f"[DEMO] Generating {count} data points simulasi...")

    init_csv_if_needed()

    for i in range(count):
        # Simulasi waktu (1 data = 2 detik, 1 hari = 43200 data)
        hour = (i / 1800) % 24  # Jam dalam sehari

        # Pola suhu harian (sin wave)
        base_temp = 27 + 8 * __import__("math").sin((hour - 6) * 3.14159 / 12)
        temp = base_temp + random.uniform(-1.5, 1.5)

        # Kelembaban (inverse suhu)
        humidity = 80 - (temp - 20) * 2 + random.uniform(-3, 3)
        humidity = max(20, min(95, humidity))

        # Soil Moisture (menurun perlahan, reset saat "disiram")
        soil_base = 70 - (i % 200) * 0.2
        soil = max(15, soil_base + random.uniform(-3, 3))

        # Cahaya (siang-malam)
        if 6 <= hour <= 18:
            light = 50 + 40 * __import__("math").sin((hour - 6) * 3.14159 / 12)
        else:
            light = 5
        light += random.uniform(-5, 5)
        light = max(0, min(100, light))

        # pH tanah
        ph = 6.5 + random.uniform(-0.5, 0.5)

        # Water level
        water_base = 80 - (i % 300) * 0.15
        water = max(10, water_base + random.uniform(-2, 2))

        # Status
        danger = temp > 35 or temp < 15 or humidity < 25 or soil < 25 or ph < 5.5 or ph > 7.5
        status = "DANGER" if danger else "OK"

        data = {
            "temperature": round(temp, 1),
            "humidity": round(humidity, 1),
            "soilMoisture": round(soil, 1),
            "lightIntensity": round(light, 1),
            "phLevel": round(ph, 2),
            "waterLevel": round(water, 1),
            "status": status,
        }

        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        row = [
            timestamp,
            data["temperature"],
            data["humidity"],
            data["soilMoisture"],
            data["lightIntensity"],
            data["phLevel"],
            data["waterLevel"],
            data["status"],
        ]

        with open(CSV_FILE, "a", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(row)

        if i % 50 == 0:
            print(f"  [{i+1:04d}/{count}] T:{data['temperature']}°C H:{data['humidity']}%")

        time.sleep(0.01)  # Kecil supaya cepat

    print(f"\n[OK] {count} data simulasi tersimpan di: {CSV_FILE}")


def init_csv_if_needed():
    """Inisialisasi header CSV jika belum ada."""
    if not os.path.exists(CSV_FILE):
        with open(CSV_FILE, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(CSV_HEADERS)


# ============================================================
# MAIN
# ============================================================
if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Smart Greenhouse IoT - Data Collector"
    )
    parser.add_argument("--port", type=str, help="Serial port (contoh: COM3, /dev/ttyUSB0)")
    parser.add_argument("--demo", action="store_true", help="Generate data simulasi (tanpa ESP32)")
    parser.add_argument("--count", type=int, default=500, help="Jumlah data demo (default: 500)")

    args = parser.parse_args()

    print("=" * 50)
    print("  SMART GREENHOUSE IoT - DATA COLLECTOR")
    print("=" * 50)
    print()

    if args.demo:
        generate_demo_data(args.count)
    else:
        collector = DataCollector(port=args.port)
        collector.collect()
