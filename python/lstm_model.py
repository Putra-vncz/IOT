"""
============================================================
LSTM MODEL - Smart Greenhouse IoT Prediction
============================================================
Model LSTM (Long Short-Term Memory) untuk memprediksi tren
kondisi lingkungan greenhouse berdasarkan data historis sensor.

LSTM adalah jenis Recurrent Neural Network (RNN) yang dirancang
khusus untuk menangani data sekuensial/time-series. LSTM memiliki
mekanisme "gate" (forget, input, output) yang memungkinkannya
mengingat atau melupakan informasi dari langkah waktu sebelumnya.

Arsitektur Model:
  Input  -> LSTM(64) -> Dropout(0.2) -> LSTM(32) -> Dropout(0.2) -> Dense(6)
  
  - Input Shape  : (sequence_length, 6 features)
  - Output Shape : (6 features) = prediksi untuk timestep berikutnya
  - Features     : temperature, humidity, soilMoisture, 
                    lightIntensity, phLevel, waterLevel

Penggunaan:
  python lstm_model.py              # Train dengan data CSV
  python lstm_model.py --demo       # Train dengan data simulasi
  python lstm_model.py --predict    # Prediksi dari data terakhir
============================================================
"""

import os
import sys
import argparse
import numpy as np
import pandas as pd
from datetime import datetime

# Suppress TensorFlow warnings
os.environ["TF_CPP_MIN_LOG_LEVEL"] = "2"

try:
    from tensorflow.keras.models import Sequential, load_model
    from tensorflow.keras.layers import LSTM, Dense, Dropout
    from tensorflow.keras.callbacks import EarlyStopping, ModelCheckpoint
    from sklearn.preprocessing import MinMaxScaler
    import joblib
except ImportError as e:
    print(f"[ERROR] Dependency missing: {e}")
    print("[TIP] Jalankan: pip install -r requirements.txt")
    sys.exit(1)


# ============================================================
# KONFIGURASI
# ============================================================
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CSV_FILE = os.path.join(BASE_DIR, "sensor_data.csv")
MODEL_FILE = os.path.join(BASE_DIR, "greenhouse_lstm_model.h5")
SCALER_FILE = os.path.join(BASE_DIR, "scaler.pkl")

# Parameter Model LSTM
SEQUENCE_LENGTH = 10    # Jumlah timestep input (window size)
PREDICTION_STEPS = 5    # Jumlah langkah prediksi ke depan
EPOCHS = 50             # Maksimum epoch training
BATCH_SIZE = 32         # Batch size training
VALIDATION_SPLIT = 0.2  # 20% data untuk validasi

# Kolom sensor yang digunakan sebagai features
SENSOR_COLUMNS = [
    "temperature", "humidity", "soilMoisture",
    "lightIntensity", "phLevel", "waterLevel"
]


# ============================================================
# GREENHOUSE LSTM CLASS
# ============================================================
class GreenhouseLSTM:
    """
    Model LSTM untuk prediksi kondisi greenhouse.
    
    Alur Kerja:
    1. Load data CSV -> Preprocessing (normalisasi 0-1)
    2. Buat sequences (sliding window)
    3. Train LSTM model
    4. Prediksi N langkah ke depan
    """

    def __init__(self):
        self.model = None
        self.scaler = MinMaxScaler(feature_range=(0, 1))
        self.is_trained = False

    # --------------------------------------------------------
    # DATA PREPROCESSING
    # --------------------------------------------------------
    def load_data(self, csv_path=CSV_FILE):
        """
        Load dan preprocessing data dari CSV.
        
        Returns:
            DataFrame dengan kolom sensor saja (tanpa timestamp/status)
        """
        if not os.path.exists(csv_path):
            print(f"[ERROR] File tidak ditemukan: {csv_path}")
            print("[TIP] Jalankan data_collector.py --demo terlebih dahulu")
            return None

        df = pd.read_csv(csv_path)
        print(f"[OK] Data loaded: {len(df)} baris dari {csv_path}")

        # Validasi kolom
        missing = [col for col in SENSOR_COLUMNS if col not in df.columns]
        if missing:
            print(f"[ERROR] Kolom tidak ditemukan: {missing}")
            return None

        # Ambil hanya kolom sensor
        sensor_data = df[SENSOR_COLUMNS].copy()

        # Handle missing values
        sensor_data = sensor_data.fillna(method="ffill").fillna(method="bfill")

        print(f"[OK] Features: {SENSOR_COLUMNS}")
        print(f"[OK] Data shape: {sensor_data.shape}")

        return sensor_data

    def normalize_data(self, data):
        """
        Normalisasi data ke range [0, 1] menggunakan MinMaxScaler.
        
        Normalisasi penting agar semua features memiliki skala yang sama,
        sehingga LSTM dapat belajar secara efektif.
        """
        normalized = self.scaler.fit_transform(data)
        
        # Simpan scaler untuk digunakan saat prediksi
        joblib.dump(self.scaler, SCALER_FILE)
        print(f"[OK] Scaler disimpan: {SCALER_FILE}")
        
        return normalized

    def create_sequences(self, data, seq_length=SEQUENCE_LENGTH):
        """
        Buat sequences untuk LSTM menggunakan sliding window.
        
        Contoh (seq_length=3):
          Data: [A, B, C, D, E]
          Seq 1: Input=[A,B,C], Target=D
          Seq 2: Input=[B,C,D], Target=E
        
        Args:
            data: Normalized data array
            seq_length: Panjang window input
            
        Returns:
            X (input sequences), y (target values)
        """
        X, y = [], []
        for i in range(len(data) - seq_length):
            X.append(data[i : i + seq_length])
            y.append(data[i + seq_length])

        X = np.array(X)
        y = np.array(y)

        print(f"[OK] Sequences dibuat:")
        print(f"     X shape: {X.shape} (samples, timesteps, features)")
        print(f"     y shape: {y.shape} (samples, features)")

        return X, y

    # --------------------------------------------------------
    # MODEL BUILDING
    # --------------------------------------------------------
    def build_model(self, input_shape):
        """
        Membangun arsitektur LSTM model.
        
        Arsitektur:
          Layer 1: LSTM(64) -> return_sequences=True
                   - 64 unit LSTM, output semua timestep ke layer berikutnya
                   - Dropout 20% untuk mencegah overfitting
                   
          Layer 2: LSTM(32) -> return_sequences=False
                   - 32 unit LSTM, output hanya timestep terakhir
                   - Dropout 20%
                   
          Layer 3: Dense(6) -> Output
                   - 6 neuron = 6 parameter sensor yang diprediksi
                   
        Loss: Mean Squared Error (MSE)
        Optimizer: Adam (adaptive learning rate)
        """
        self.model = Sequential([
            LSTM(64, return_sequences=True, input_shape=input_shape),
            Dropout(0.2),
            LSTM(32, return_sequences=False),
            Dropout(0.2),
            Dense(len(SENSOR_COLUMNS))
        ])

        self.model.compile(
            optimizer="adam",
            loss="mse",
            metrics=["mae"]
        )

        print("\n[OK] Model LSTM berhasil dibangun:")
        self.model.summary()
        return self.model

    # --------------------------------------------------------
    # TRAINING
    # --------------------------------------------------------
    def train(self, csv_path=CSV_FILE):
        """
        Training model LSTM dengan data dari CSV.
        
        Proses:
        1. Load data dari CSV
        2. Normalisasi (MinMaxScaler)
        3. Buat sequences (sliding window)
        4. Split train/validation
        5. Train model dengan EarlyStopping
        6. Simpan model terlatih
        """
        print("\n" + "=" * 50)
        print("  LSTM MODEL TRAINING")
        print("=" * 50 + "\n")

        # 1. Load data
        data = self.load_data(csv_path)
        if data is None:
            return False

        if len(data) < SEQUENCE_LENGTH + 10:
            print(f"[ERROR] Data terlalu sedikit (min {SEQUENCE_LENGTH + 10} baris)")
            return False

        # 2. Normalisasi
        print("\n--- Normalisasi Data ---")
        normalized = self.normalize_data(data.values)

        # 3. Create sequences
        print("\n--- Membuat Sequences ---")
        X, y = self.create_sequences(normalized)

        # 4. Build model
        print("\n--- Membangun Model ---")
        input_shape = (X.shape[1], X.shape[2])
        self.build_model(input_shape)

        # 5. Callbacks
        callbacks = [
            EarlyStopping(
                monitor="val_loss",
                patience=10,
                restore_best_weights=True,
                verbose=1
            ),
            ModelCheckpoint(
                MODEL_FILE,
                monitor="val_loss",
                save_best_only=True,
                verbose=1
            )
        ]

        # 6. Training
        print(f"\n--- Training Model ---")
        print(f"    Epochs: {EPOCHS}, Batch: {BATCH_SIZE}, Val Split: {VALIDATION_SPLIT}")
        print()

        history = self.model.fit(
            X, y,
            epochs=EPOCHS,
            batch_size=BATCH_SIZE,
            validation_split=VALIDATION_SPLIT,
            callbacks=callbacks,
            verbose=1
        )

        self.is_trained = True

        # 7. Results
        final_loss = history.history["loss"][-1]
        final_val_loss = history.history["val_loss"][-1]
        final_mae = history.history["mae"][-1]

        print(f"\n--- Hasil Training ---")
        print(f"    Loss (MSE)     : {final_loss:.6f}")
        print(f"    Val Loss (MSE) : {final_val_loss:.6f}")
        print(f"    MAE            : {final_mae:.6f}")
        print(f"    Model disimpan : {MODEL_FILE}")

        return True

    # --------------------------------------------------------
    # PREDICTION
    # --------------------------------------------------------
    def load_trained_model(self):
        """Load model yang sudah ditraining."""
        if not os.path.exists(MODEL_FILE):
            print(f"[ERROR] Model tidak ditemukan: {MODEL_FILE}")
            print("[TIP] Jalankan training terlebih dahulu")
            return False

        self.model = load_model(MODEL_FILE)
        self.scaler = joblib.load(SCALER_FILE)
        self.is_trained = True
        print(f"[OK] Model loaded: {MODEL_FILE}")
        return True

    def predict_next(self, recent_data, steps=PREDICTION_STEPS):
        """
        Prediksi N langkah ke depan.
        
        Proses:
        1. Normalisasi data input terbaru
        2. Prediksi 1 langkah ke depan
        3. Tambahkan hasil ke input
        4. Ulangi untuk N langkah
        5. Denormalisasi hasil
        
        Args:
            recent_data: DataFrame/array data terbaru (min SEQUENCE_LENGTH baris)
            steps: Jumlah langkah prediksi ke depan
            
        Returns:
            List of dict dengan prediksi untuk setiap langkah
        """
        if not self.is_trained:
            if not self.load_trained_model():
                return None

        # Convert ke numpy array jika DataFrame
        if isinstance(recent_data, pd.DataFrame):
            recent_data = recent_data[SENSOR_COLUMNS].values

        # Normalisasi
        normalized = self.scaler.transform(recent_data)

        # Ambil sequence terakhir
        current_seq = normalized[-SEQUENCE_LENGTH:].copy()
        predictions = []

        for step in range(steps):
            # Reshape ke (1, seq_length, features)
            input_seq = current_seq.reshape(1, SEQUENCE_LENGTH, len(SENSOR_COLUMNS))

            # Prediksi
            pred_normalized = self.model.predict(input_seq, verbose=0)

            # Denormalisasi
            pred_actual = self.scaler.inverse_transform(pred_normalized)[0]

            # Simpan prediksi
            pred_dict = {}
            for i, col in enumerate(SENSOR_COLUMNS):
                pred_dict[col] = round(float(pred_actual[i]), 2)
            pred_dict["step"] = step + 1

            predictions.append(pred_dict)

            # Update sequence (geser window + tambah prediksi baru)
            current_seq = np.vstack([current_seq[1:], pred_normalized[0]])

        return predictions

    def predict_from_csv(self, csv_path=CSV_FILE, steps=PREDICTION_STEPS):
        """Prediksi dari data CSV terakhir."""
        data = self.load_data(csv_path)
        if data is None:
            return None

        if len(data) < SEQUENCE_LENGTH:
            print(f"[ERROR] Data terlalu sedikit (min {SEQUENCE_LENGTH} baris)")
            return None

        predictions = self.predict_next(data, steps)
        return predictions


# ============================================================
# DEMO DATA GENERATION
# ============================================================
def generate_demo_and_train():
    """Generate data demo lalu train model."""
    # Import dan jalankan demo data generator
    from data_collector import generate_demo_data

    print("=" * 50)
    print("  DEMO MODE: Generate Data + Train LSTM")
    print("=" * 50 + "\n")

    # Generate data
    generate_demo_data(count=500)

    # Train model
    print()
    model = GreenhouseLSTM()
    success = model.train()

    if success:
        # Test prediksi
        print("\n--- Test Prediksi ---")
        predictions = model.predict_from_csv()
        if predictions:
            print("\nPrediksi 5 langkah ke depan:")
            print("-" * 70)
            for pred in predictions:
                step = pred["step"]
                print(
                    f"  Step {step}: "
                    f"T={pred['temperature']:.1f}°C "
                    f"H={pred['humidity']:.1f}% "
                    f"Soil={pred['soilMoisture']:.1f}% "
                    f"Light={pred['lightIntensity']:.1f}% "
                    f"pH={pred['phLevel']:.2f} "
                    f"Water={pred['waterLevel']:.1f}%"
                )
            print("-" * 70)

    return success


# ============================================================
# MAIN
# ============================================================
if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Smart Greenhouse IoT - LSTM Prediction Model"
    )
    parser.add_argument("--demo", action="store_true",
                        help="Generate data demo lalu train model")
    parser.add_argument("--train", action="store_true",
                        help="Train model dari data CSV yang ada")
    parser.add_argument("--predict", action="store_true",
                        help="Prediksi dari data CSV terakhir")
    parser.add_argument("--steps", type=int, default=5,
                        help="Jumlah langkah prediksi (default: 5)")

    args = parser.parse_args()

    if args.demo:
        generate_demo_and_train()

    elif args.train:
        model = GreenhouseLSTM()
        model.train()

    elif args.predict:
        model = GreenhouseLSTM()
        predictions = model.predict_from_csv(steps=args.steps)
        if predictions:
            print("\nHasil Prediksi:")
            for pred in predictions:
                print(f"  Step {pred['step']}: {pred}")

    else:
        # Default: demo mode
        print("Gunakan --help untuk melihat opsi")
        print("Contoh:")
        print("  python lstm_model.py --demo     # Demo: generate + train")
        print("  python lstm_model.py --train    # Train dari CSV")
        print("  python lstm_model.py --predict  # Prediksi")
