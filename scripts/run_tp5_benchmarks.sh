#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

export API_HOST_PORT=18080
export DB_HOST_PORT=15432

COMPOSE=(docker compose --project-name velov-tp5-benchmark)
RESULTS_DIR="benchmarks/tp5/results"
RAW_DIR="$RESULTS_DIR/raw"
RESOURCE_DIR="$RESULTS_DIR/resources"
mkdir -p "$RAW_DIR" "$RESOURCE_DIR"

{
  printf 'captured_at_utc=%s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)"
  printf 'git_commit=%s\n' "$(git rev-parse --short HEAD)"
  printf 'platform=%s\n' "$(uname -a)"
  printf 'logical_cpus=%s\n' "$(nproc)"
  printf 'memory_available_kib=%s\n' "$(awk '/MemAvailable:/ {print $2}' /proc/meminfo)"
  printf 'docker=%s\n' "$(docker version --format '{{.Server.Version}}')"
  printf 'compose=%s\n' "$(docker compose version --short)"
  printf 'locust=%s\n' "$(.venv/bin/python -m locust --version)"
} > "$RESULTS_DIR/environment.txt"

wait_until_ready() {
  for _ in $(seq 1 60); do
    if curl --fail --silent "http://127.0.0.1:${API_HOST_PORT}/ready" >/dev/null; then
      return
    fi
    sleep 1
  done
  "${COMPOSE[@]}" logs api db
  printf 'API readiness timed out\n' >&2
  return 1
}

warm_up_workers() {
  for _ in $(seq 1 20); do
    curl --fail --silent --show-error \
      -H 'Content-Type: application/json' \
      -d '{"station_id":3,"timestamp":"2026-10-06T08:00:00+02:00","capacity":20,"bikes_available":12,"temperature":14.5,"is_raining":false}' \
      "http://127.0.0.1:${API_HOST_PORT}/v1/predict" >/dev/null
  done
}

run_load() {
  local cpu_limit="$1"
  local workers="$2"
  local users="$3"
  local config="$4"
  local prefix="$RAW_DIR/${config}_${users}users"
  local resource_file="$RESOURCE_DIR/${config}_${users}users.tsv"
  local locust_pid
  local process_stats
  local available_memory
  local container_ids
  local container_stats

  printf 'Starting %s: %s users, %s CPU(s), %s worker(s)\n' \
    "$config" "$users" "$cpu_limit" "$workers"

  .venv/bin/python -m locust \
    -f benchmarks/tp5/locustfile.py \
    --headless \
    --host "http://127.0.0.1:${API_HOST_PORT}" \
    --users "$users" \
    --spawn-rate 10 \
    --run-time 75s \
    --csv "$prefix" \
    --csv-full-history \
    > "${prefix}.log" 2>&1 &
  locust_pid=$!

  printf 'timestamp_utc\tlocust_cpu_pct\tlocust_rss_kib\tmem_available_kib\tcontainer_stats\n' > "$resource_file"
  mapfile -t container_ids < <("${COMPOSE[@]}" ps -q api db)
  while kill -0 "$locust_pid" 2>/dev/null; do
    process_stats="$(ps -p "$locust_pid" -o %cpu=,rss= | awk '{printf "%s\t%s", $1, $2}')"
    available_memory="$(awk '/MemAvailable:/ {print $2}' /proc/meminfo)"
    container_stats="$(docker stats --no-stream --format '{{.Name}} {{.CPUPerc}} {{.MemUsage}}' "${container_ids[@]}" | tr '\n' ';')"
    printf '%s\t%s\t%s\t%s\t%s\n' \
      "$(date -u +%Y-%m-%dT%H:%M:%SZ)" \
      "${process_stats:-0.0$'\t'0}" \
      "$available_memory" \
      "$container_stats" >> "$resource_file"
    sleep 5
  done
  wait "$locust_pid"
}

"${COMPOSE[@]}" up -d db

for config in "1.0 1 1cpu_1worker" "2.0 2 2cpu_2workers"; do
  read -r API_CPUS API_WORKERS config_name <<< "$config"
  export API_CPUS API_WORKERS
  "${COMPOSE[@]}" up -d --no-deps --force-recreate api
  wait_until_ready
  warm_up_workers

  for users in 10 25 50 100 150; do
    run_load "$API_CPUS" "$API_WORKERS" "$users" "$config_name"
  done
done

.venv/bin/python scripts/summarize_tp5_benchmarks.py \
  --raw-dir "$RAW_DIR" \
  --output-dir "$RESULTS_DIR"
