#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."
if [[ -z "${API_KEY:-}" ]]; then
  printf 'Définir API_KEY dans l’environnement avant le benchmark.\n' >&2
  exit 1
fi
export VELOV_API_KEY="$API_KEY"
docker_context="${TP5_DOCKER_CONTEXT:-$(docker context show)}"
endpoint="$(docker context inspect "$docker_context" --format '{{.Endpoints.docker.Host}}')"
case "$endpoint" in
  unix://*) ;;
  *) printf 'TP5 exige un socket Docker local (contexte : %s).\n' "$docker_context" >&2; exit 1 ;;
esac
DOCKER=(docker --context "$docker_context")
docker_cpus="$("${DOCKER[@]}" info --format '{{.NCPU}}')"
python="${TP5_PYTHON:-.venv/bin/python}"
locust_version="$("$python" -m locust --version)"
"$python" -c 'import matplotlib'

export API_HOST_PORT="${API_HOST_PORT:-18080}"
export DB_HOST_PORT="${DB_HOST_PORT:-15432}"
export GIT_COMMIT="$(git rev-parse --short HEAD)"
export IMAGE_NAME=velov-api-tp5
export API_HOST_BIND=127.0.0.1 DB_HOST_BIND=127.0.0.1
export API_OMP_THREADS=1 API_BLAS_THREADS=1

mkdir -p benchmarks/tp5/results
results="$(mktemp -d "benchmarks/tp5/results/run-$(date -u +%Y%m%dT%H%M%SZ)-XXXXXX")"
raw="$results/raw"
mkdir "$raw" "$results/resources"
project="velov-tp5-$(basename "$results" | tr '[:upper:]' '[:lower:]')"
COMPOSE=("${DOCKER[@]}" compose --project-name "$project")

cleanup() {
  if [[ -n "${locust_pid:-}" ]]; then
    kill -TERM "$locust_pid" 2>/dev/null || true
    wait "$locust_pid" 2>/dev/null || true
  fi
  "${COMPOSE[@]}" stop
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
printf 'Résultats : %s\n' "$results"

{
  date -u +captured_at_utc=%Y-%m-%dT%H:%M:%SZ
  printf 'git_commit=%s\nplatform=%s\nproject=%s\n' "$GIT_COMMIT" "$(uname -a)" "$project"
  git status --short --untracked-files=no
  "${DOCKER[@]}" info --format 'docker={{.ServerVersion}} cpus={{.NCPU}} memory_bytes={{.MemTotal}} arch={{.Architecture}}'
  "${COMPOSE[@]}" version --short
  printf '%s\n' "$locust_version"
} > "$results/environment.txt"

wait_until_ready() {
  for _ in $(seq 1 60); do
    if curl --fail --silent --max-time 2 "http://127.0.0.1:${API_HOST_PORT}/ready" >/dev/null; then
      return
    fi
    sleep 1
  done
  "${COMPOSE[@]}" logs api db
  return 1
}

run_load() {
  local users="$1" config="$2"
  local prefix="$raw/${config}_${users}users"
  local resource_file="$results/resources/${config}_${users}users.tsv"
  local process_stats container_stats container_ids run_time
  # 10 utilisateurs/s, puis environ 60 s au palier.
  run_time=$((60 + (users + 9) / 10))
  container_ids="$("${COMPOSE[@]}" ps -q api db)"

  printf 'Mesure %s, %s utilisateurs\n' "$config" "$users"
  TP5_REQUESTS_CSV="${prefix}_requests.csv" "$python" -m locust \
    -f benchmarks/tp5/locustfile.py --headless --host "http://127.0.0.1:${API_HOST_PORT}" \
    --users "$users" --spawn-rate 10 --run-time "${run_time}s" --stop-timeout 12 \
    --exit-code-on-error 0 --csv "$prefix" --csv-full-history > "${prefix}.log" 2>&1 &
  locust_pid=$!

  printf 'timestamp_utc\tlocust_cpu_pct\tlocust_rss_kib\tcontainer_stats\n' > "$resource_file"
  while kill -0 "$locust_pid" 2>/dev/null; do
    if ! process_stats="$(ps -p "$locust_pid" -o %cpu=,rss= | awk '{printf "%s\t%s", $1, $2}')"; then
      break
    fi
    # Les identifiants Docker, un par ligne, doivent être passés séparément.
    # shellcheck disable=SC2086
    container_stats="$("${DOCKER[@]}" stats --no-stream --format '{{.Name}} {{.CPUPerc}} {{.MemUsage}}' $container_ids | tr '\n' ';')"
    printf '%s\t%s\t%s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" \
      "${process_stats:-$'\t'}" "$container_stats" >> "$resource_file"
    sleep 5
  done
  wait "$locust_pid"
  locust_pid=
}

"${COMPOSE[@]}" build api
"${COMPOSE[@]}" up -d --wait db
max_workers=2
if (( docker_cpus < 2 )); then
  printf 'Comparaison à deux CPU indisponible : Docker expose %s CPU(s).\n' "$docker_cpus"
  max_workers=1
fi
for workers in $(seq 1 "$max_workers"); do
  export API_CPUS="$workers" API_WORKERS="$workers"
  config_name="${workers}cpu_${workers}worker"
  "${COMPOSE[@]}" up -d --no-deps --force-recreate api
  wait_until_ready
  "${DOCKER[@]}" inspect --format 'image={{.Image}} cpus_nano={{.HostConfig.NanoCpus}} command={{json .Config.Cmd}}' \
    "$("${COMPOSE[@]}" ps -q api)" >> "$results/environment.txt"
  printf 'header = "X-API-Key: %s"\n' "$API_KEY" | \
    curl --config - --fail --silent --show-error \
      "http://127.0.0.1:${API_HOST_PORT}/v1/model" > "$results/model.json"
  for _ in $(seq 1 20); do
    printf 'header = "X-API-Key: %s"\nheader = "Content-Type: application/json"\n' "$API_KEY" | \
      curl --config - --fail --silent --show-error --max-time 10 \
      -d '{"station_id":3,"timestamp":"2026-10-06T08:00:00+02:00","capacity":20,"bikes_available":12,"temperature":14.5,"is_raining":false}' \
      "http://127.0.0.1:${API_HOST_PORT}/v1/predict" >/dev/null
  done
  for users in 10 25 50 100 150; do
    run_load "$users" "$config_name"
  done
  "${COMPOSE[@]}" logs --no-color api > "$results/resources/${config_name}_api.log"
done

"$python" scripts/summarize_tp5_benchmarks.py --raw-dir "$raw" --output-dir "$results" --max-workers "$max_workers"
