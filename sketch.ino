/*
 * ============================================================
 * SMART GREENHOUSE IoT MONITORING SYSTEM
 * ============================================================
 * Proyek    : Sistem Monitoring Greenhouse Cerdas
 * Platform  : ESP32 DevKit C V4
 * Simulator : Wokwi (VS Code / Web)
 * Matakuliah: Internet of Things (IoT)
 * 
 * Komponen:
 *   - ESP32 DevKit C V4 (Mikrokontroler)
 *   - CD74HC4067 16-Channel Analog Multiplexer (MUX)
 *   - DHT22 (Sensor Suhu & Kelembaban Digital)
 *   - 4 Potentiometer (Simulasi Sensor Analog)
 *   - LCD 16x2 I2C (Display Lokal)
 *   - 3 LED (Indikator Status: Hijau/Kuning/Merah)
 *
 * Konsep Multiplexer (MUX):
 *   CD74HC4067 adalah multiplexer/demultiplexer analog 16-channel.
 *   Dalam mode MUX, ia memilih 1 dari 16 input analog dan
 *   menghubungkannya ke 1 pin output (SIG). Pemilihan channel
 *   dikontrol oleh 4 pin digital (S0-S3) menggunakan kode biner.
 *   
 *   Keuntungan: Hanya membutuhkan 1 pin ADC + 4 pin digital
 *   untuk membaca hingga 16 sensor analog.
 *   
 *   Pada simulasi Wokwi, sensor dihubungkan langsung ke pin ADC
 *   ESP32 karena keterbatasan komponen simulator. Namun, logika
 *   pemilihan channel MUX tetap diimplementasikan dalam kode.
 *
 * Data Output:
 *   Data sensor dikirim via Serial (115200 baud) dalam format
 *   JSON untuk diproses oleh Python LSTM backend.
 * ============================================================
 */

#include <Wire.h>
#include <LiquidCrystal_I2C.h>
#include <ArduinoJson.h>
#include "DHT.h"

// ============================================================
// PIN CONFIGURATION
// ============================================================

// --- MUX Control Pins (CD74HC4067) ---
// Pin S0-S3 mengontrol pemilihan channel (0-15)
// Binary: S3 S2 S1 S0 -> Channel Number
// 0000 = Ch0, 0001 = Ch1, 0010 = Ch2, ...
#define MUX_S0  16
#define MUX_S1  17
#define MUX_S2   5
#define MUX_S3  18

// MUX Signal Output Pin (ke ADC ESP32)
#define MUX_SIG 34

// --- Sensor Pins (Direct Connection untuk Wokwi) ---
#define PIN_SOIL_MOISTURE  34   // Pot1 -> MUX Channel 0
#define PIN_LIGHT          35   // Pot2 -> MUX Channel 1
#define PIN_PH             32   // Pot3 -> MUX Channel 2
#define PIN_WATER_LEVEL    33   // Pot4 -> MUX Channel 3

// --- DHT22 Sensor (Digital - Tidak melalui MUX) ---
#define DHT_PIN   4
#define DHT_TYPE  DHT22

// --- LED Indikator ---
#define LED_GREEN   25   // Status: Normal/Aman
#define LED_YELLOW  26   // Status: Peringatan
#define LED_RED     27   // Status: Bahaya

// --- LCD I2C ---
#define LCD_ADDR  0x27
#define LCD_COLS  16
#define LCD_ROWS   2

// ============================================================
// THRESHOLD VALUES (Batas Nilai Sensor)
// ============================================================
#define TEMP_MAX        35.0    // Suhu maksimum (°C)
#define TEMP_MIN        15.0    // Suhu minimum (°C)
#define HUMIDITY_MAX    85.0    // Kelembaban maksimum (%)
#define HUMIDITY_MIN    25.0    // Kelembaban minimum (%)
#define SOIL_DRY        25.0    // Tanah terlalu kering (%)
#define SOIL_WET        85.0    // Tanah terlalu basah (%)
#define LIGHT_MIN       15.0    // Cahaya terlalu rendah (%)
#define PH_MIN           5.5    // pH terlalu asam
#define PH_MAX           7.5    // pH terlalu basa
#define WATER_MIN       20.0    // Level air terlalu rendah (%)

// ============================================================
// TIMING CONFIGURATION
// ============================================================
#define SENSOR_READ_INTERVAL   2000   // Baca sensor tiap 2 detik
#define DISPLAY_CYCLE_INTERVAL 3000   // Ganti halaman LCD tiap 3 detik

// ============================================================
// GLOBAL OBJECTS & VARIABLES
// ============================================================

LiquidCrystal_I2C lcd(LCD_ADDR, LCD_COLS, LCD_ROWS);
DHT dht(DHT_PIN, DHT_TYPE);

// Struktur data sensor
struct GreenhouseData {
  float temperature;      // °C (dari DHT22)
  float humidity;         // %  (dari DHT22)
  float soilMoisture;     // %  (dari Pot1 / MUX Ch0)
  float lightIntensity;   // %  (dari Pot2 / MUX Ch1)
  float phLevel;          // 0-14 (dari Pot3 / MUX Ch2)
  float waterLevel;       // %  (dari Pot4 / MUX Ch3)
  String status;          // OK / WARNING / DANGER
};

GreenhouseData sensorData;

// Timing variables
unsigned long lastSensorRead = 0;
unsigned long lastDisplayUpdate = 0;
int currentDisplayPage = 0;
const int TOTAL_DISPLAY_PAGES = 3;

// Data counter
unsigned long dataCount = 0;

// ============================================================
// MULTIPLEXER FUNCTIONS
// ============================================================

/**
 * selectMuxChannel - Memilih channel pada CD74HC4067
 * 
 * Cara kerja: Set pin S0-S3 sesuai representasi biner channel.
 * Contoh: Channel 5 = 0101 binary -> S0=1, S1=0, S2=1, S3=0
 * 
 * @param channel Nomor channel (0-15)
 */
void selectMuxChannel(int channel) {
  digitalWrite(MUX_S0, (channel)      & 0x01);
  digitalWrite(MUX_S1, (channel >> 1) & 0x01);
  digitalWrite(MUX_S2, (channel >> 2) & 0x01);
  digitalWrite(MUX_S3, (channel >> 3) & 0x01);
  delayMicroseconds(5);  // Settling time untuk MUX switching
}

/**
 * readMuxChannel - Membaca nilai analog dari channel MUX
 * 
 * Proses: Select channel -> Delay -> Baca ADC dari pin SIG
 * Di hardware nyata, semua sensor terhubung ke MUX channels
 * dan dibaca melalui 1 pin SIG.
 * 
 * @param channel Nomor channel MUX (0-15)
 * @return Nilai ADC (0-4095 untuk ESP32 12-bit)
 */
int readMuxChannel(int channel) {
  selectMuxChannel(channel);
  return analogRead(MUX_SIG);
}

// ============================================================
// SENSOR READING
// ============================================================

/**
 * readAllSensors - Membaca semua sensor greenhouse
 * 
 * Untuk simulasi Wokwi: sensor dibaca langsung dari pin ADC
 * Untuk hardware nyata: gunakan readMuxChannel() untuk setiap sensor
 */
void readAllSensors() {
  // === DHT22: Temperature & Humidity (Digital Sensor) ===
  // DHT22 terhubung langsung ke ESP32 (bukan melalui MUX)
  float t = dht.readTemperature();
  float h = dht.readHumidity();
  
  // Validasi (DHT22 kadang return NaN saat pertama dibaca)
  sensorData.temperature = isnan(t) ? 25.0 : t;
  sensorData.humidity    = isnan(h) ? 50.0 : h;

  // === Analog Sensors via MUX Channels ===
  // Di simulasi Wokwi: baca langsung dari pin masing-masing
  // Di hardware nyata: semua melalui readMuxChannel()

  /*
   * HARDWARE NYATA (menggunakan CD74HC4067):
   * int rawSoil  = readMuxChannel(0);  // Channel 0
   * int rawLight = readMuxChannel(1);  // Channel 1
   * int rawPh    = readMuxChannel(2);  // Channel 2
   * int rawWater = readMuxChannel(3);  // Channel 3
   */

  // SIMULASI WOKWI (direct pin reading):
  int rawSoil  = analogRead(PIN_SOIL_MOISTURE);  // Pot1
  int rawLight = analogRead(PIN_LIGHT);           // Pot2
  int rawPh    = analogRead(PIN_PH);              // Pot3
  int rawWater = analogRead(PIN_WATER_LEVEL);     // Pot4

  // === Konversi Nilai ADC ke Unit Sensor ===
  // ESP32 ADC: 12-bit (0-4095)
  
  sensorData.soilMoisture   = map(rawSoil,  0, 4095, 0, 100);
  sensorData.lightIntensity = map(rawLight, 0, 4095, 0, 100);
  sensorData.phLevel        = (float)map(rawPh, 0, 4095, 0, 1400) / 100.0;
  sensorData.waterLevel     = map(rawWater, 0, 4095, 0, 100);

  // === Evaluasi Status ===
  evaluateStatus();
}

// ============================================================
// STATUS EVALUATION
// ============================================================

/**
 * evaluateStatus - Evaluasi kondisi greenhouse
 * 
 * Kategori:
 *   DANGER  - Ada parameter kritis di luar batas aman
 *   WARNING - Ada parameter mendekati batas
 *   OK      - Semua parameter dalam batas normal
 */
void evaluateStatus() {
  bool danger = false;
  bool warning = false;

  // Cek Suhu
  if (sensorData.temperature > TEMP_MAX || sensorData.temperature < TEMP_MIN)
    danger = true;
  else if (sensorData.temperature > (TEMP_MAX - 5) || sensorData.temperature < (TEMP_MIN + 5))
    warning = true;

  // Cek Kelembaban
  if (sensorData.humidity > HUMIDITY_MAX || sensorData.humidity < HUMIDITY_MIN)
    danger = true;
  else if (sensorData.humidity > (HUMIDITY_MAX - 10) || sensorData.humidity < (HUMIDITY_MIN + 10))
    warning = true;

  // Cek Kelembaban Tanah
  if (sensorData.soilMoisture < SOIL_DRY || sensorData.soilMoisture > SOIL_WET)
    danger = true;
  else if (sensorData.soilMoisture < (SOIL_DRY + 10))
    warning = true;

  // Cek Cahaya
  if (sensorData.lightIntensity < LIGHT_MIN)
    warning = true;

  // Cek pH Tanah
  if (sensorData.phLevel < PH_MIN || sensorData.phLevel > PH_MAX)
    danger = true;

  // Cek Level Air
  if (sensorData.waterLevel < WATER_MIN)
    danger = true;
  else if (sensorData.waterLevel < (WATER_MIN + 15))
    warning = true;

  // Set status string
  if (danger) {
    sensorData.status = "DANGER";
  } else if (warning) {
    sensorData.status = "WARNING";
  } else {
    sensorData.status = "OK";
  }
}

// ============================================================
// LED CONTROL
// ============================================================

/**
 * updateLEDs - Update LED indikator sesuai status
 * 
 * Hijau  = Semua normal
 * Kuning = Ada peringatan
 * Merah  = Ada bahaya/kritis
 */
void updateLEDs() {
  if (sensorData.status == "DANGER") {
    digitalWrite(LED_RED,    HIGH);
    digitalWrite(LED_YELLOW, LOW);
    digitalWrite(LED_GREEN,  LOW);
  } else if (sensorData.status == "WARNING") {
    digitalWrite(LED_RED,    LOW);
    digitalWrite(LED_YELLOW, HIGH);
    digitalWrite(LED_GREEN,  LOW);
  } else {
    digitalWrite(LED_RED,    LOW);
    digitalWrite(LED_YELLOW, LOW);
    digitalWrite(LED_GREEN,  HIGH);
  }
}

// ============================================================
// LCD DISPLAY
// ============================================================

/**
 * updateDisplay - Menampilkan data sensor di LCD 16x2
 * 
 * Halaman berputar otomatis setiap DISPLAY_CYCLE_INTERVAL:
 *   Page 0: Suhu & Kelembaban Udara
 *   Page 1: Kelembaban Tanah & Cahaya
 *   Page 2: pH Tanah & Level Air
 */
void updateDisplay() {
  lcd.clear();

  switch (currentDisplayPage) {
    case 0:
      lcd.setCursor(0, 0);
      lcd.print("Suhu : ");
      lcd.print(sensorData.temperature, 1);
      lcd.print((char)223);  // Simbol derajat
      lcd.print("C");
      lcd.setCursor(0, 1);
      lcd.print("Humid: ");
      lcd.print(sensorData.humidity, 1);
      lcd.print(" %");
      break;

    case 1:
      lcd.setCursor(0, 0);
      lcd.print("Soil : ");
      lcd.print(sensorData.soilMoisture, 0);
      lcd.print(" %");
      lcd.setCursor(0, 1);
      lcd.print("Light: ");
      lcd.print(sensorData.lightIntensity, 0);
      lcd.print(" %");
      break;

    case 2:
      lcd.setCursor(0, 0);
      lcd.print("pH   : ");
      lcd.print(sensorData.phLevel, 1);
      lcd.setCursor(0, 1);
      lcd.print("Water: ");
      lcd.print(sensorData.waterLevel, 0);
      lcd.print(" %");
      break;
  }
}

// ============================================================
// SERIAL JSON OUTPUT
// ============================================================

/**
 * sendJsonData - Kirim data sensor dalam format JSON via Serial
 * 
 * Format output:
 * {
 *   "temperature": 28.5,
 *   "humidity": 65.0,
 *   "soilMoisture": 45.0,
 *   "lightIntensity": 72.0,
 *   "phLevel": 6.5,
 *   "waterLevel": 80.0,
 *   "status": "OK",
 *   "timestamp": 12345,
 *   "dataCount": 1
 * }
 * 
 * Data JSON ini dibaca oleh Python backend untuk:
 *   1. Disimpan ke CSV (data_collector.py)
 *   2. Dianalisis dengan LSTM (lstm_model.py)
 *   3. Ditampilkan di dashboard web (server.py)
 */
void sendJsonData() {
  StaticJsonDocument<384> doc;

  doc["temperature"]    = round(sensorData.temperature * 10.0) / 10.0;
  doc["humidity"]       = round(sensorData.humidity * 10.0) / 10.0;
  doc["soilMoisture"]   = round(sensorData.soilMoisture * 10.0) / 10.0;
  doc["lightIntensity"] = round(sensorData.lightIntensity * 10.0) / 10.0;
  doc["phLevel"]        = round(sensorData.phLevel * 100.0) / 100.0;
  doc["waterLevel"]     = round(sensorData.waterLevel * 10.0) / 10.0;
  doc["status"]         = sensorData.status;
  doc["timestamp"]      = millis();
  doc["dataCount"]      = dataCount;

  // Kirim JSON + newline via Serial
  serializeJson(doc, Serial);
  Serial.println();
  
  dataCount++;
}

// ============================================================
// MUX DEMO - Demonstrasi pembacaan channel MUX
// ============================================================

/**
 * demoMuxScan - Scan semua 16 channel MUX dan tampilkan hasilnya
 * 
 * Fungsi ini mendemonstrasikan cara kerja multiplexer:
 * - Iterasi melalui channel 0-15
 * - Set pin S0-S3 sesuai channel
 * - Baca nilai ADC dari pin SIG
 * 
 * Di simulasi, hanya channel 0-3 yang terhubung ke potentiometer.
 * Channel lain akan membaca nilai floating (noise).
 */
void demoMuxScan() {
  Serial.println("--- MUX Channel Scan (CD74HC4067) ---");
  Serial.println("Ch | S3 S2 S1 S0 | ADC Value");
  Serial.println("---|-------------|----------");
  
  for (int ch = 0; ch < 16; ch++) {
    selectMuxChannel(ch);
    delay(10);
    int val = analogRead(MUX_SIG);
    
    Serial.print(" ");
    if (ch < 10) Serial.print(" ");
    Serial.print(ch);
    Serial.print(" |  ");
    Serial.print((ch >> 3) & 1);
    Serial.print("  ");
    Serial.print((ch >> 2) & 1);
    Serial.print("  ");
    Serial.print((ch >> 1) & 1);
    Serial.print("  ");
    Serial.print(ch & 1);
    Serial.print("  |  ");
    Serial.println(val);
  }
  Serial.println("-------------------------------------\n");
}

// ============================================================
// SETUP
// ============================================================

void setup() {
  // Serial Communication
  Serial.begin(115200);
  delay(500);
  
  Serial.println();
  Serial.println("=============================================");
  Serial.println("  SMART GREENHOUSE IoT MONITORING SYSTEM");
  Serial.println("  ESP32 + CD74HC4067 MUX + LSTM Prediction");
  Serial.println("=============================================");
  Serial.println();

  // --- Inisialisasi MUX Control Pins ---
  pinMode(MUX_S0, OUTPUT);
  pinMode(MUX_S1, OUTPUT);
  pinMode(MUX_S2, OUTPUT);
  pinMode(MUX_S3, OUTPUT);
  
  // Reset MUX ke channel 0
  selectMuxChannel(0);

  // --- Inisialisasi LED Pins ---
  pinMode(LED_GREEN,  OUTPUT);
  pinMode(LED_YELLOW, OUTPUT);
  pinMode(LED_RED,    OUTPUT);

  // --- Startup LED Sequence ---
  Serial.println("[INIT] LED startup sequence...");
  digitalWrite(LED_RED, HIGH);
  delay(250);
  digitalWrite(LED_RED, LOW);
  digitalWrite(LED_YELLOW, HIGH);
  delay(250);
  digitalWrite(LED_YELLOW, LOW);
  digitalWrite(LED_GREEN, HIGH);
  delay(250);

  // --- Inisialisasi LCD I2C ---
  Serial.println("[INIT] LCD I2C initializing...");
  lcd.init();
  lcd.backlight();
  lcd.setCursor(0, 0);
  lcd.print("Smart Greenhouse");
  lcd.setCursor(0, 1);
  lcd.print("IoT Monitor v1.0");

  // --- Inisialisasi DHT22 ---
  Serial.println("[INIT] DHT22 sensor initializing...");
  dht.begin();

  // --- MUX Channel Demo ---
  Serial.println("[INIT] MUX channel demonstration:");
  Serial.println();
  demoMuxScan();

  // --- System Info ---
  Serial.println("[INFO] Sensor Configuration:");
  Serial.println("  MUX Ch0 -> Soil Moisture  (Pin 34)");
  Serial.println("  MUX Ch1 -> Light Sensor   (Pin 35)");
  Serial.println("  MUX Ch2 -> pH Sensor      (Pin 32)");
  Serial.println("  MUX Ch3 -> Water Level    (Pin 33)");
  Serial.println("  Digital -> DHT22 Temp/Hum (Pin 4)");
  Serial.println();
  Serial.println("[INFO] Output: JSON via Serial @ 115200 baud");
  Serial.println("[INFO] Interval: 2 seconds");
  Serial.println("[INFO] System ready! Starting monitoring...");
  Serial.println();

  delay(2000);
  lcd.clear();
}

// ============================================================
// MAIN LOOP
// ============================================================

void loop() {
  unsigned long now = millis();

  // --- Baca Sensor (setiap 2 detik) ---
  if (now - lastSensorRead >= SENSOR_READ_INTERVAL) {
    lastSensorRead = now;
    
    readAllSensors();   // Baca semua sensor (via MUX + DHT22)
    updateLEDs();       // Update indikator LED
    sendJsonData();     // Kirim data JSON via Serial
  }

  // --- Update LCD Display (setiap 3 detik, bergilir) ---
  if (now - lastDisplayUpdate >= DISPLAY_CYCLE_INTERVAL) {
    lastDisplayUpdate = now;
    updateDisplay();
    currentDisplayPage = (currentDisplayPage + 1) % TOTAL_DISPLAY_PAGES;
  }
}
