# Foundry - Project Creation & Management Service
# Python-based REST API for project scaffolding and template management

FROM python:3.11-slim

# Install system dependencies
RUN apt-get update && apt-get install -y \
    bash \
    curl \
    libpq-dev \
    gcc \
    git \
    && rm -rf /var/lib/apt/lists/*

# Set working directory
WORKDIR /app

# Copy requirements first for better caching
COPY requirements.txt .

# Install Python dependencies
RUN pip install --no-cache-dir -r requirements.txt

# Copy application code
COPY . .

# Create directories for templates and projects
RUN mkdir -p /app/templates /app/projects

# Expose the HTTP port
EXPOSE 3335

# Health check
HEALTHCHECK --interval=30s --timeout=10s --start-period=10s --retries=3 \
    CMD curl -f http://localhost:3335/health || exit 1

# Set environment variables
ENV PYTHONUNBUFFERED=1
ENV FOUNDRY_PORT=3335
ENV FOUNDRY_HOST=0.0.0.0

# Start the application
CMD ["python", "-m", "main"]
