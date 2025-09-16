#!/bin/bash
set -euo pipefail

if [ $# -lt 1 ]; then
    echo "Usage: $0 <url1> [url2] [url3] ..."
    echo "Example: $0 https://example.com https://wikipedia.org"
    exit 1
fi

echo "Starting Multi-Container Pipeline"
echo "================================="

# Clean previous runs
docker-compose down -v 2>/dev/null

COMPOSE="docker-compose"
FETCHER_CTN="pipeline-fetcher"
PROCESSOR_CTN="pipeline-processor"
ANALYZER_CTN="pipeline-analyzer"
VOLUME_NAME="pipeline-shared-data"

# Create temporary directory
TEMP_DIR=$(mktemp -d)
trap 'rm -rf "${TEMP_DIR:-}"' EXIT
URLS_FILE="$TEMP_DIR/urls.txt"

# Create URL list
if (( $# > 0 )); then
  printf "%s\n" "$@" > "$URLS_FILE"
elif [[ -f "test_urls.txt" ]]; then
  cat test_urls.txt > "$URLS_FILE"
else
  echo "No URLs provided and no test_urls.txt found." >&2
  exit 1
fi

echo "URLs to process:"
cat "$TEMP_DIR/urls.txt"
echo ""

# Build containers
echo "Building containers..."
$COMPOSE build --no-cache

# Start pipeline
echo "Starting pipeline..."
$COMPOSE up -d

# Wait for containers to initialize
sleep 3

# make sure have dir: /shared/input
docker exec "$FETCHER_CTN" sh -lc 'mkdir -p /shared/input'

# Inject URLs
echo "Injecting URLs..."
docker cp "$URLS_FILE" "$FETCHER_CTN":/shared/input/urls.txt

# Monitor completion
echo "Processing..."
MAX_WAIT=120  # 5 minutes timeout

start_ts=$(date +%s)
while :; do
  # find final_report.json
  if docker run --rm -v "$VOLUME_NAME":/shared alpine sh -lc 'test -f /shared/analysis/final_report.json'; then
    echo "Pipeline complete!"
    break
  fi

  now_ts=$(date +%s)
  elapsed=$(( now_ts - start_ts ))

  if (( elapsed >= MAX_WAIT )); then
    echo "Pipeline timeout after $MAX_WAIT seconds"
    docker run --rm -v "$VOLUME_NAME":/shared alpine sh -lc 'echo "--- /shared/status"; ls -l /shared/status; echo "--- /shared/processed"; ls -l /shared/processed | head; echo "--- /shared/analysis"; ls -l /shared/analysis || true'
    $COMPOSE down
    exit 1
  fi

  sleep 2
done

# Extract results
OUTDIR="output"
if [ -e "$OUTDIR" ] && [ ! -d "$OUTDIR" ]; then
  echo "Error: '$OUTDIR' exists but is not a directory: $(readlink -f "$OUTDIR")"
  echo "Please remove/rename it and rerun."
  exit 1
fi

mkdir -p "$OUTDIR"

docker run --rm -v "$VOLUME_NAME":/shared alpine \
  sh -lc 'echo "--- /shared/analysis"; ls -l /shared/analysis || true'

docker run --rm \
  -v "$VOLUME_NAME":/shared \
  -v "$PWD/$OUTDIR":/out \
  alpine sh -lc 'cp -vf /shared/analysis/final_report.json /out/'

ls -l "$OUTDIR"/final_report.json

# Cleanup
$COMPOSE down

echo "Final report saved to output/final_report.json"