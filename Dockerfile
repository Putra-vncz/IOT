# ============================================================
# Smart Greenhouse IoT - Dockerfile
# Python Flask API + Web Dashboard
# ============================================================

FROM python:3.10-slim

WORKDIR /app

# Install Python dependencies
COPY python/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

# Copy Python backend
COPY python/ ./python/

# Copy dashboard
COPY dashboard/ ./dashboard/

# Copy documentation
COPY README.md ./

# Generate demo data + train LSTM model at build time
RUN cd python && python data_collector.py --demo --count 500
RUN cd python && python lstm_model.py --train

# Expose Flask port
EXPOSE 5000

# Run Flask server in demo mode
CMD ["python", "python/server.py", "--demo", "--port", "5000"]
