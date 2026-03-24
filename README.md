# 🌿 Smart Greenhouse IoT Monitoring System

> **Sistem Monitoring Greenhouse Cerdas** menggunakan ESP32 + Multiplexer CD74HC4067 + LSTM Neural Network
>
> Matakuliah: **Internet of Things (IoT)**

---

## ⚡ Quick Start (Docker)

```bash
git clone https://github.com/Putra-vncz/IOT.git
cd IOT
docker-compose up --build
# Buka http://localhost:5000
```

> **Hanya butuh Docker!** Tidak perlu install Python, pip, atau dependency lainnya.
> LSTM model otomatis di-train saat build. Dashboard langsung bisa diakses.

---

## 📋 Deskripsi Proyek

Sistem monitoring lingkungan greenhouse secara real-time menggunakan mikrokontroler **ESP32** yang membaca data dari **5 sensor** melalui **CD74HC4067 analog multiplexer** (16-channel). Data sensor dianalisis menggunakan model **LSTM (Long Short-Term Memory)** untuk memprediksi tren kondisi lingkungan ke depan.

### Arsitektur Sistem

```
┌──────────────────────────────────────────────┐
│              WOKWI SIMULATION                │
│                                              │
│  [5 Sensor] ──► CD74HC4067 MUX ──► ESP32    │
│                                    │  │      │
│                              LCD ◄─┘  │      │
│                              LEDs     Serial │
└───────────────────────────────┼───────────────┘
                                │
                    ┌───────────▼──────────┐
                    │   PYTHON BACKEND     │
                    │  Data Collector      │
                    │  LSTM Model          │
                    │  Flask API Server    │
                    └───────────┬──────────┘
                                │
                    ┌───────────▼──────────┐
                    │   WEB DASHBOARD      │
                    │  Real-time Charts    │
                    │  LSTM Predictions    │
                    │  Sensor Status       │
                    └──────────────────────┘
```

### Teknologi & Metode

| Komponen | Teknologi | Keterangan |
|----------|-----------|------------|
| Mikrokontroler | ESP32 DevKit C V4 | WiFi + Bluetooth, 12-bit ADC |
| Multiplexer | CD74HC4067 | 16-channel analog MUX |
| Simulator | Wokwi (VS Code) | Simulasi rangkaian ESP32 |
| Metode ML | **LSTM** | Time-series prediction |
| Backend | Python + Flask | REST API + Data processing |
| Dashboard | HTML/CSS/JS + Chart.js | Real-time visualization |

---

## 🔌 Konsep Multiplexer (MUX)

**CD74HC4067** adalah multiplexer/demultiplexer analog 16-channel:
- **Multiplexer (MUX)**: Memilih 1 dari 16 input → 1 output
- Dikontrol oleh 4 pin digital (S0-S3) menggunakan kode biner
- Keuntungan: Hemat pin GPIO (1 ADC + 4 digital = 16 sensor)

```
Channel 0 (Soil)  ──┐
Channel 1 (Light) ──┤
Channel 2 (pH)    ──┼── CD74HC4067 ──► SIG ──► ESP32 ADC Pin 34
Channel 3 (Water) ──┤     MUX
Channel 4-15      ──┘   S0-S3 ◄── ESP32 GPIO 16,17,5,18
```

---

## 🧠 Konsep LSTM

**LSTM (Long Short-Term Memory)** adalah jenis Recurrent Neural Network (RNN) yang dirancang untuk data sekuensial/time-series.

### Mengapa LSTM?
- Data sensor berurutan waktu (time-series)
- LSTM dapat mengingat pola jangka panjang (misal: siklus suhu harian)
- Cocok untuk prediksi tren ke depan

### Arsitektur Model
```
Input (10 timesteps × 6 features)
         │
    LSTM Layer 1 (64 units, return_sequences=True)
         │
    Dropout (0.2)
         │
    LSTM Layer 2 (32 units)
         │
    Dropout (0.2)
         │
    Dense Layer (6 outputs)
         │
Output: Prediksi 6 parameter sensor
```

---

## 📁 Struktur File

```
IOT/
├── diagram.json          # Rangkaian Wokwi (ESP32 + MUX + sensor)
├── sketch.ino            # Firmware ESP32 Arduino
├── wokwi.toml            # Konfigurasi Wokwi simulator
├── libraries.txt         # Dependensi library Arduino
├── README.md             # Dokumentasi proyek (file ini)
│
├── python/
│   ├── requirements.txt  # Dependensi Python
│   ├── data_collector.py # Baca data Serial → CSV
│   ├── lstm_model.py     # Training & prediksi LSTM
│   └── server.py         # Flask API server
│
└── dashboard/
    ├── index.html         # Halaman dashboard
    ├── style.css          # Styling (dark mode)
    └── script.js          # Logic & charts
```

---

## 🚀 Cara Menjalankan

### 1. Simulasi Wokwi (ESP32)

**Opsi A: Wokwi VS Code Extension**
```bash
# 1. Install Wokwi extension di VS Code
# 2. Buka folder IOT di VS Code
# 3. Ctrl+Shift+P → "Wokwi: Start Simulator"
# 4. Putar potentiometer untuk mengubah nilai sensor
```

**Opsi B: Wokwi Web (wokwi.com)**
```bash
# 1. Buka https://wokwi.com
# 2. Buat proyek baru → ESP32
# 3. Copy isi diagram.json ke tab diagram
# 4. Copy isi sketch.ino ke tab kode
# 5. Klik Run
```

### 2. Python Backend

```bash
# Install dependencies
cd python
pip install -r requirements.txt

# Generate data demo (tanpa ESP32)
python data_collector.py --demo --count 500

# Train LSTM model
python lstm_model.py --train

# Atau langsung demo (generate + train)
python lstm_model.py --demo

# Jalankan API server
python server.py --demo
# Server berjalan di http://localhost:5000
```

### 3. Web Dashboard

```bash
# Opsi 1: Buka via Flask server (setelah step 2)
# Buka browser → http://localhost:5000

# Opsi 2: Buka langsung (demo mode otomatis)
# Double-click dashboard/index.html
```

---

## 📊 API Endpoints

| Endpoint | Method | Deskripsi |
|----------|--------|-----------|
| `/api/sensor-data` | GET | Data sensor terbaru |
| `/api/history?limit=100` | GET | Data historis |
| `/api/predictions?steps=5` | GET | Prediksi LSTM |
| `/api/status` | GET | Status sistem |

---

## 🛠️ Komponen Sensor Greenhouse

| Sensor | MUX Channel | Parameter | Range |
|--------|-------------|-----------|-------|
| DHT22 | Digital (langsung) | Suhu & Kelembaban | 0-50°C, 0-100% |
| Pot 1 | CH0 | Kelembaban Tanah | 0-100% |
| Pot 2 | CH1 | Intensitas Cahaya | 0-100% |
| Pot 3 | CH2 | pH Tanah | 0-14 |
| Pot 4 | CH3 | Level Air | 0-100% |

---

## ⚙️ Threshold & Status

| Status | Kondisi | LED |
|--------|---------|-----|
| 🟢 OK | Semua parameter normal | Hijau |
| 🟡 WARNING | Mendekati batas | Kuning |
| 🔴 DANGER | Di luar batas aman | Merah |

---

## 📝 Lisensi

Proyek ini dibuat untuk keperluan akademik matakuliah IoT.
