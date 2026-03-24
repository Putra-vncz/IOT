/**
 * ============================================================
 * SMART GREENHOUSE IoT DASHBOARD - JAVASCRIPT
 * ============================================================
 * Handles:
 *  - Fetching data from Flask API
 *  - Updating sensor cards in real-time
 *  - Chart.js line charts for monitoring
 *  - LSTM prediction visualization
 *  - Demo mode (standalone tanpa server)
 * ============================================================
 */

// ============================================================
// CONFIGURATION
// ============================================================
const API_BASE = 'http://localhost:5000/api';
const UPDATE_INTERVAL = 3000;    // Update setiap 3 detik
const MAX_CHART_POINTS = 30;     // Maksimal data points di chart
const DEMO_MODE_FALLBACK = true; // Auto-switch ke demo jika API tidak tersedia

// Sensor definitions
const SENSORS = {
    temperature:    { label: 'Suhu',        unit: '°C', min: 0,  max: 50,  safeMin: 15,   safeMax: 35,  color: '#ef4444', icon: '🌡️' },
    humidity:       { label: 'Kelembaban',   unit: '%',  min: 0,  max: 100, safeMin: 25,   safeMax: 85,  color: '#3b82f6', icon: '💧' },
    soilMoisture:   { label: 'Tanah',        unit: '%',  min: 0,  max: 100, safeMin: 25,   safeMax: 85,  color: '#10b981', icon: '🌱' },
    lightIntensity: { label: 'Cahaya',       unit: '%',  min: 0,  max: 100, safeMin: 15,   safeMax: 100, color: '#f59e0b', icon: '☀️' },
    phLevel:        { label: 'pH',           unit: '',   min: 0,  max: 14,  safeMin: 5.5,  safeMax: 7.5, color: '#8b5cf6', icon: '⚗️' },
    waterLevel:     { label: 'Level Air',    unit: '%',  min: 0,  max: 100, safeMin: 20,   safeMax: 100, color: '#06b6d4', icon: '🚿' }
};

// ============================================================
// STATE
// ============================================================
let isOnline = false;
let isDemoMode = false;
let demoStep = 0;
let currentChartSensor = 'temperature';
let chartData = {};
let mainChart = null;
let predictionChart = null;
let updateTimer = null;

// Initialize chart data buffers
Object.keys(SENSORS).forEach(key => {
    chartData[key] = [];
});

// ============================================================
// INITIALIZATION
// ============================================================
document.addEventListener('DOMContentLoaded', () => {
    initCharts();
    initEventListeners();
    startUpdates();
    updateClock();
    setInterval(updateClock, 1000);
});

function initEventListeners() {
    // Chart sensor toggle buttons
    document.querySelectorAll('.btn-chart').forEach(btn => {
        btn.addEventListener('click', () => {
            document.querySelectorAll('.btn-chart').forEach(b => b.classList.remove('active'));
            btn.classList.add('active');
            currentChartSensor = btn.dataset.sensor;
            updateMainChart();
        });
    });
}

// ============================================================
// CLOCK
// ============================================================
function updateClock() {
    const now = new Date();
    const time = now.toLocaleTimeString('id-ID', { hour: '2-digit', minute: '2-digit', second: '2-digit' });
    document.getElementById('current-time').textContent = time;
}

// ============================================================
// DATA FETCHING
// ============================================================
async function fetchSensorData() {
    try {
        const response = await fetch(`${API_BASE}/sensor-data`, { signal: AbortSignal.timeout(3000) });
        if (!response.ok) throw new Error('API error');
        const result = await response.json();
        if (result.success) {
            setOnlineStatus(true, result.mode === 'demo' ? 'Demo' : 'Live');
            return result.data;
        }
    } catch (e) {
        // API tidak tersedia
    }
    
    // Fallback ke demo mode
    if (DEMO_MODE_FALLBACK) {
        isDemoMode = true;
        setOnlineStatus(true, 'Demo (Local)');
        return generateDemoData();
    }
    
    setOnlineStatus(false);
    return null;
}

async function fetchPredictions() {
    try {
        const response = await fetch(`${API_BASE}/predictions?steps=5`, { signal: AbortSignal.timeout(5000) });
        if (!response.ok) throw new Error('API error');
        const result = await response.json();
        if (result.success) {
            document.getElementById('prediction-model').textContent = `Model: ${result.model}`;
            return result.predictions;
        }
    } catch (e) {
        // Fallback predictions
    }
    
    return generateDemoPredictions();
}

async function fetchStatus() {
    try {
        const response = await fetch(`${API_BASE}/status`, { signal: AbortSignal.timeout(3000) });
        if (!response.ok) throw new Error('API error');
        const result = await response.json();
        if (result.success) {
            updateSystemInfo(result);
            return;
        }
    } catch (e) {
        // offline
    }
    
    updateSystemInfo({
        server: isDemoMode ? 'demo' : 'offline',
        demo_mode: isDemoMode,
        csv_rows: chartData.temperature.length,
        lstm_model: false
    });
}

// ============================================================
// DEMO DATA GENERATION
// ============================================================
function generateDemoData() {
    const hour = (demoStep / 30) % 24;
    const temp = 27 + 8 * Math.sin((hour - 6) * Math.PI / 12) + (Math.random() - 0.5) * 3;
    const humidity = Math.max(20, Math.min(95, 80 - (temp - 20) * 2 + (Math.random() - 0.5) * 6));
    const soilBase = 70 - (demoStep % 200) * 0.2;
    const soil = Math.max(15, soilBase + (Math.random() - 0.5) * 6);
    let light = hour >= 6 && hour <= 18 ? 50 + 40 * Math.sin((hour - 6) * Math.PI / 12) : 5;
    light = Math.max(0, Math.min(100, light + (Math.random() - 0.5) * 10));
    const ph = 6.5 + (Math.random() - 0.5) * 1;
    const waterBase = 80 - (demoStep % 300) * 0.15;
    const water = Math.max(10, waterBase + (Math.random() - 0.5) * 4);
    
    const danger = temp > 35 || temp < 15 || humidity < 25 || soil < 25 || ph < 5.5 || ph > 7.5;
    const warning = temp > 30 || temp < 20 || humidity < 35 || soil < 35 || light < 15 || water < 35;
    
    demoStep++;
    
    return {
        temperature: Math.round(temp * 10) / 10,
        humidity: Math.round(humidity * 10) / 10,
        soilMoisture: Math.round(soil * 10) / 10,
        lightIntensity: Math.round(light * 10) / 10,
        phLevel: Math.round(ph * 100) / 100,
        waterLevel: Math.round(water * 10) / 10,
        status: danger ? 'DANGER' : (warning ? 'WARNING' : 'OK'),
        timestamp: new Date().toLocaleTimeString('id-ID')
    };
}

function generateDemoPredictions() {
    const lastData = {};
    Object.keys(SENSORS).forEach(key => {
        const arr = chartData[key];
        lastData[key] = arr.length > 0 ? arr[arr.length - 1] : 25;
    });
    
    const predictions = [];
    for (let i = 1; i <= 5; i++) {
        const pred = { step: i };
        Object.keys(SENSORS).forEach(key => {
            const base = lastData[key];
            const drift = (Math.random() - 0.5) * 3 * i * 0.3;
            pred[key] = Math.round((base + drift) * 100) / 100;
        });
        predictions.push(pred);
    }
    
    document.getElementById('prediction-model').textContent = 'Model: Demo (Trend)';
    return predictions;
}

// ============================================================
// UI UPDATES
// ============================================================
function setOnlineStatus(online, modeText = '') {
    isOnline = online;
    const badge = document.getElementById('system-status');
    const dot = badge.querySelector('.status-dot');
    const text = badge.querySelector('.status-text');
    
    if (online) {
        dot.className = 'status-dot connected';
        text.textContent = modeText || 'Connected';
    } else {
        dot.className = 'status-dot error';
        text.textContent = 'Offline';
    }
}

function updateSensorCards(data) {
    if (!data) return;
    
    Object.keys(SENSORS).forEach(key => {
        const sensor = SENSORS[key];
        const value = data[key];
        if (value === undefined || value === null) return;
        
        // Update value
        const valEl = document.getElementById(`val-${key}`);
        if (valEl) {
            valEl.textContent = key === 'phLevel' ? value.toFixed(2) : value.toFixed(1);
        }
        
        // Update bar
        const barEl = document.getElementById(`bar-${key}`);
        if (barEl) {
            const percent = ((value - sensor.min) / (sensor.max - sensor.min)) * 100;
            barEl.style.width = Math.max(0, Math.min(100, percent)) + '%';
        }
        
        // Update card danger/warning class
        const cardId = key === 'soilMoisture' ? 'card-soil' :
                       key === 'lightIntensity' ? 'card-light' :
                       key === 'phLevel' ? 'card-ph' :
                       key === 'waterLevel' ? 'card-water' :
                       `card-${key}`;
        const cardEl = document.getElementById(cardId);
        if (cardEl) {
            cardEl.classList.remove('danger', 'warning');
            if (value < sensor.safeMin || value > sensor.safeMax) {
                cardEl.classList.add('danger');
            } else if (value < sensor.safeMin * 1.15 || value > sensor.safeMax * 0.95) {
                cardEl.classList.add('warning');
            }
        }
        
        // Buffer data for charts
        chartData[key].push(value);
        if (chartData[key].length > MAX_CHART_POINTS) {
            chartData[key].shift();
        }
    });
}

function updateSystemInfo(info) {
    const el = (id, text) => {
        const e = document.getElementById(id);
        if (e) e.textContent = text;
    };
    
    el('info-server', info.server === 'running' || info.server === 'demo' ? '✅ Active' : '❌ Offline');
    el('info-mode', info.demo_mode ? '🎮 Demo' : '📡 Live');
    el('info-csv', info.csv_rows !== undefined ? `${info.csv_rows} rows` : '--');
    el('info-lstm', info.lstm_model ? '✅ Loaded' : '⚠️ Not loaded');
    el('info-update', new Date().toLocaleTimeString('id-ID'));
}

// ============================================================
// CHARTS
// ============================================================
function initCharts() {
    // Shared chart options
    const sharedOptions = {
        responsive: true,
        maintainAspectRatio: false,
        interaction: { mode: 'index', intersect: false },
        plugins: {
            legend: {
                labels: { color: '#94a3b8', font: { family: 'Inter', size: 11 } }
            }
        },
        scales: {
            x: {
                grid: { color: 'rgba(255,255,255,0.04)' },
                ticks: { color: '#64748b', font: { size: 10 }, maxTicksLimit: 8 }
            },
            y: {
                grid: { color: 'rgba(255,255,255,0.04)' },
                ticks: { color: '#64748b', font: { size: 10 } }
            }
        },
        elements: {
            point: { radius: 2, hoverRadius: 5 },
            line: { tension: 0.4, borderWidth: 2 }
        }
    };
    
    // Main chart
    const mainCtx = document.getElementById('main-chart').getContext('2d');
    mainChart = new Chart(mainCtx, {
        type: 'line',
        data: {
            labels: [],
            datasets: [{
                label: SENSORS[currentChartSensor].label,
                data: [],
                borderColor: SENSORS[currentChartSensor].color,
                backgroundColor: hexToRgba(SENSORS[currentChartSensor].color, 0.1),
                fill: true
            }]
        },
        options: sharedOptions
    });
    
    // Prediction chart
    const predCtx = document.getElementById('prediction-chart').getContext('2d');
    predictionChart = new Chart(predCtx, {
        type: 'line',
        data: {
            labels: [],
            datasets: [
                {
                    label: 'Aktual',
                    data: [],
                    borderColor: '#10b981',
                    backgroundColor: hexToRgba('#10b981', 0.1),
                    fill: true
                },
                {
                    label: 'Prediksi LSTM',
                    data: [],
                    borderColor: '#8b5cf6',
                    backgroundColor: hexToRgba('#8b5cf6', 0.1),
                    borderDash: [5, 5],
                    fill: true
                }
            ]
        },
        options: {
            ...sharedOptions,
            plugins: {
                ...sharedOptions.plugins,
                legend: {
                    labels: { color: '#94a3b8', font: { family: 'Inter', size: 11 }, usePointStyle: true }
                }
            }
        }
    });
}

function updateMainChart() {
    if (!mainChart) return;
    
    const sensor = SENSORS[currentChartSensor];
    const data = chartData[currentChartSensor];
    const labels = data.map((_, i) => `T-${data.length - i}`);
    
    mainChart.data.labels = labels;
    mainChart.data.datasets[0].label = sensor.label;
    mainChart.data.datasets[0].data = [...data];
    mainChart.data.datasets[0].borderColor = sensor.color;
    mainChart.data.datasets[0].backgroundColor = hexToRgba(sensor.color, 0.1);
    mainChart.update('none');
}

function updatePredictionChart(predictions) {
    if (!predictionChart || !predictions) return;
    
    const sensor = currentChartSensor;
    const actual = chartData[sensor].slice(-10);
    const predValues = predictions.map(p => p[sensor]);
    
    // Labels
    const labels = [
        ...actual.map((_, i) => `T-${actual.length - i}`),
        ...predictions.map(p => `P+${p.step}`)
    ];
    
    // Actual data  (fill prediction spots with null)
    const actualData = [...actual, ...new Array(predictions.length).fill(null)];
    
    // Prediction data (fill actual spots with null, except bridge point)
    const predData = [...new Array(actual.length - 1).fill(null), actual[actual.length - 1], ...predValues];
    
    predictionChart.data.labels = labels;
    predictionChart.data.datasets[0].data = actualData;
    predictionChart.data.datasets[1].data = predData;
    predictionChart.update('none');
}

// ============================================================
// UPDATE LOOP
// ============================================================
async function update() {
    // Fetch sensor data
    const data = await fetchSensorData();
    updateSensorCards(data);
    updateMainChart();
    
    // Fetch predictions (less frequently)
    if (demoStep % 3 === 0 || !isDemoMode) {
        const predictions = await fetchPredictions();
        updatePredictionChart(predictions);
    }
    
    // Fetch status
    if (demoStep % 5 === 0 || !isDemoMode) {
        await fetchStatus();
    }
}

function startUpdates() {
    update(); // Initial update
    updateTimer = setInterval(update, UPDATE_INTERVAL);
}

// ============================================================
// UTILITIES
// ============================================================
function hexToRgba(hex, alpha) {
    const r = parseInt(hex.slice(1, 3), 16);
    const g = parseInt(hex.slice(3, 5), 16);
    const b = parseInt(hex.slice(5, 7), 16);
    return `rgba(${r}, ${g}, ${b}, ${alpha})`;
}
