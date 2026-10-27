# Debian-based and pinned to 3.11 to match ruff's target-version in
# pyproject.toml and the Python that CI runs.
FROM python:3.11-slim

WORKDIR /app

# Dependencies are installed before the source is copied, so editing code
# doesn't invalidate this layer.
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

# Docker Compose bind-mounts the source over /app for hot reload, so this copy
# only matters when the image is run without that mount.
COPY . .

EXPOSE 8000

# --host 0.0.0.0 so the port is reachable from outside the container;
# --reload so edits on the host take effect without a rebuild.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--reload"]
