# Example Project Container
# General-purpose development environment with Node.js, Python, and build tools

FROM node:18-slim

# Install essential tools and languages
RUN apt-get update && apt-get install -y \
    bash \
    coreutils \
    git \
    curl \
    wget \
    vim \
    nano \
    python3 \
    python3-pip \
    make \
    g++ \
    gcc \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

# Create non-root user for security
RUN useradd -m -u 1000 devuser && chown devuser:devuser /workspace
USER devuser

# Set working directory
WORKDIR /workspace

# Keep container running
CMD ["tail", "-f", "/dev/null"]
