#!/usr/bin/env bash
# Orquestador del benchmark (corre en el servidor, sin interaccion).
# Uso: bash orchestrate_bench.sh apy|fastapi|flask
# MySQL 8 + el framework elegido en Docker con los limites del proyecto; k6 corre en el cliente via SSM.
# Variables requeridas: BUCKET, CLIENT_ID, SERVER_IP, DB_PASS, ROOT_PASS.
# Opcionales: AWS_REGION (us-east-2), RUNS (3).
set -euo pipefail
FW=${1:?Uso: orchestrate_bench.sh apy|fastapi|flask}
export AWS_DEFAULT_REGION=${AWS_REGION:-us-east-2}
BUCKET=${BUCKET:?Definir BUCKET}
CLIENT_ID=${CLIENT_ID:?Definir CLIENT_ID}
SERVER_IP=${SERVER_IP:?Definir SERVER_IP (IP privada del servidor)}
DB_PASS=${DB_PASS:?Definir DB_PASS}
ROOT_PASS=${ROOT_PASS:?Definir ROOT_PASS}
RUNS=${RUNS:-3}
APP=/opt/bench/app
RES=$APP/results/$FW
DB_URL="mysql+pymysql://bench_user:${DB_PASS}@bench_mysql:3306/bench_apy"
IMG=benchmarks-apy-server:latest
SRV=bench_server

case $FW in
  apy)
    PORT=4201
    SRV_CMD=(python3 benchmarks/bench_apy.py)
    SRV_ENV=(-e APY_HOST=0.0.0.0 -e APY_PORT=4201 -e APY_THREADS=1 -e APY_HTTP_ENGINE=selector
             -e DB_TYPE=mysql -e DB_HOST=bench_mysql -e DB_PORT=3306 -e DB_NAME=bench_apy
             -e DB_USER=bench_user -e DB_PASS="$DB_PASS")
    ;;
  fastapi)
    PORT=4202
    SRV_CMD=(uvicorn benchmarks.bench_fastapi:app --host 0.0.0.0 --port 4202 --workers 1 --no-access-log)
    SRV_ENV=(-e DB_URL="$DB_URL")
    ;;
  flask)
    PORT=4203
    SRV_CMD=(gunicorn -w 1 --threads 1 -b 0.0.0.0:4203 benchmarks.bench_flask:app)
    SRV_ENV=(-e DB_URL="$DB_URL")
    ;;
  *) echo "Framework no soportado: $FW (use apy, fastapi o flask)"; exit 1 ;;
esac

log() { echo "[$(date -u +%FT%TZ)] $*"; }

wait_cmd() {
  local st
  while true; do
    st=$(aws ssm get-command-invocation --command-id "$1" --instance-id "$CLIENT_ID" --query Status --output text 2>/dev/null || echo Pending)
    case $st in Success|Failed|Cancelled|TimedOut) echo "$st"; return ;; esac
    sleep 5
  done
}

run_k6() {
  local tag=$1; shift
  cat > /tmp/ssm_params.json <<EOF
{"commands":["aws s3 cp s3://$BUCKET/scripts/run_k6.sh /tmp/run_k6.sh && sed -i 's/\\r$//' /tmp/run_k6.sh && PORT=$PORT RESULTS_PREFIX=results/$FW SERVER_IP=$SERVER_IP BUCKET=$BUCKET bash /tmp/run_k6.sh $tag $*"]}
EOF
  local cid
  cid=$(aws ssm send-command --instance-ids "$CLIENT_ID" --document-name AWS-RunShellScript \
        --parameters file:///tmp/ssm_params.json --timeout-seconds 900 --query Command.CommandId --output text)
  log "$tag -> $(wait_cmd "$cid")"
}

run_item() {
  local tag=$1 mon=$2; shift 2
  python3 "$APP/benchmarks/monitor_docker_stats.py" "$SRV" "$RES/${tag}_res.csv" "$mon" &
  local mpid=$!
  run_k6 "$tag" "$@"
  wait "$mpid" || true
  sleep 5
}

mkdir -p "$RES"
cd "$APP"

log "1. Construyendo imagen"
docker build -q -f benchmarks/Dockerfile.bench -t "$IMG" .

log "2. MySQL 8 (450M, 1 CPU)"
docker network create bench_net >/dev/null 2>&1 || true
docker rm -f bench_mysql "$SRV" >/dev/null 2>&1 || true
docker run -d --name bench_mysql --network bench_net --cpus 1.0 --memory 450m \
  -e MYSQL_DATABASE=bench_apy -e MYSQL_USER=bench_user -e MYSQL_PASSWORD="$DB_PASS" -e MYSQL_ROOT_PASSWORD="$ROOT_PASS" \
  mysql:8.0 --default-authentication-plugin=mysql_native_password --max_connections=150 \
  --innodb_buffer_pool_size=128M --innodb_log_buffer_size=16M --performance_schema=OFF
for _ in $(seq 1 60); do
  docker exec bench_mysql mysqladmin ping -h localhost -u root -p"$ROOT_PASS" --silent 2>/dev/null && break
  sleep 3
done
sleep 15

log "3. Seed de BD, versiones y pruebas unitarias"
docker run --rm --network bench_net -v "$APP:/app" -w /app "$IMG" python3 benchmarks/schema_seed.py --db-url "$DB_URL"
docker run --rm --network bench_net -v "$APP:/app" -w /app "$IMG" bash -c "python3 --version > results/$FW/benchmark_versions.txt; pip freeze >> results/$FW/benchmark_versions.txt; python3 tests/run_tests.py > results/$FW/unit_tests.txt 2>&1 || true"
if [ "$FW" = apy ]; then
  docker run --rm --network bench_net -v "$APP:/app" -w /app "$IMG" bash -c "radon raw -s benchmarks/bench_apy.py > results/$FW/radon_maintainability.txt; radon cc -a benchmarks/bench_apy.py >> results/$FW/radon_maintainability.txt; radon mi benchmarks/bench_apy.py >> results/$FW/radon_maintainability.txt"
fi

log "4. Iniciando $FW en puerto $PORT (400M, 1 CPU)"
docker run -d --name "$SRV" --network bench_net --cpus 1.0 --memory 400m --ulimit nofile=65535:65535 \
  -p "$PORT:$PORT" -v "$APP:/app" -w /app "${SRV_ENV[@]}" "$IMG" "${SRV_CMD[@]}"
sleep 5
curl -sf "http://127.0.0.1:$PORT/echo/get?value=ok" >/dev/null || { docker logs "$SRV"; log "$FW no responde"; exit 1; }
log "$FW responde OK"

log "5. E1 Echo: 5 metodos x 100 VUs x $RUNS corridas"
for m in GET POST PUT DELETE PATCH; do
  for r in $(seq 1 "$RUNS"); do
    run_item "${FW}_echo-${m,,}_100vu_run${r}" 185 k6_echo.js 100 150s "$m"
  done
done

log "6. E2+E3 CRUD: 50/100/200 VUs x $RUNS corridas"
for vus in 50 100 200; do
  for r in $(seq 1 "$RUNS"); do
    run_item "${FW}_crud_full_${vus}vu_run${r}" 215 k6_crud.js "$vus" 180s
  done
done

docker rm -f "$SRV" >/dev/null 2>&1 || true

log "7. Sincronizando resumenes k6 desde S3"
aws s3 sync "s3://$BUCKET/results/$FW/" "$RES/"

log "8. Analisis estadistico"
docker run --rm -v "$APP:/app" -w /app "$IMG" python3 benchmarks/analyze_results.py --results-dir "/app/results/$FW" || log "analyze_results fallo"

log "9. Empaquetando y subiendo a S3"
cd "$APP" && python3 -m zipfile -c "/opt/bench/${FW}_results.zip" "results/$FW"
aws s3 cp "/opt/bench/${FW}_results.zip" "s3://$BUCKET/final/${FW}_results.zip"
log "FIN: $(ls "$RES" | wc -l) archivos en $RES"
