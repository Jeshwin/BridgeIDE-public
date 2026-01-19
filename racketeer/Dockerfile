# Racketeer - Container Manager Service Dockerfile
# Python-based WebSocket service for managing Docker containers

FROM python:3.11-slim

# Install system dependencies
RUN apt-get update && apt-get install -y \
    bash \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Set working directory
WORKDIR /app

# Copy requirements first for better caching
COPY requirements.txt .

# Install Python dependencies
RUN pip install --no-cache-dir -r requirements.txt

# Copy application code
COPY . ./racketeer/

# Create necessary directories
RUN mkdir -p /app/projects

# Expose the WebSocket port
EXPOSE 3333

# Health check
HEALTHCHECK --interval=30s --timeout=10s --start-period=5s --retries=3 \
    CMD curl -f http://localhost:3333/health || exit 1

# Set environment variables
ENV PYTHONUNBUFFERED=1
ENV RACKETEER_PORT=3333
ENV RACKETEER_HOST=0.0.0.0

# Start the application
CMD ["python", "-m", "racketeer.main"]
