# TheRoost Project Container
# Python development environment with Poetry

FROM python:3.11-slim

# Install essential tools
RUN apt-get update && apt-get install -y \
    bash \
    coreutils \
    git \
    curl \
    vim \
    nano \
    && rm -rf /var/lib/apt/lists/*

# Install Poetry
RUN pip install --no-cache-dir poetry

# Configure Poetry to not create virtual environments (we're in a container)
RUN poetry config virtualenvs.create false

# Create non-root user for security
RUN useradd -m -u 1000 devuser && chown devuser:devuser /workspace
USER devuser

# Set working directory
WORKDIR /workspace

# Keep container running
CMD ["tail", "-f", "/dev/null"]
