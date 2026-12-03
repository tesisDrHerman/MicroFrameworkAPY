#!/usr/bin/env bash
# Corre una prueba k6 de APY desde el cliente y sube el resumen y el log a S3.
# Uso: run_k6.sh TAG SCRIPT VUS DURACION [METODO]
# Variables requeridas: BUCKET, SERVER_IP. Opcionales: PORT (4201), RESULTS_PREFIX (results), AWS_REGION (us-east-2).
set -uo pipefail
export AWS_DEFAULT_REGION=${AWS_REGION:-us-east-2}
export LANG=C.UTF-8 PYTHONIOENCODING=utf-8
TAG=$1; SCRIPT=$2; VUS=$3; DURATION=$4; METHOD=${5:-}
BUCKET=${BUCKET:?Definir BUCKET}
SERVER_IP=${SERVER_IP:?Definir SERVER_IP}
PORT=${PORT:-4201}
RESULTS_PREFIX=${RESULTS_PREFIX:-results}
OUT=/opt/bench/out
mkdir -p "$OUT"
EXTRA=()
if [ -n "$METHOD" ]; then EXTRA=(-e "METHOD=$METHOD"); fi
k6 run -e BASE_URL="http://$SERVER_IP:$PORT" -e VUS="$VUS" -e DURATION="$DURATION" "${EXTRA[@]}" \
  --summary-export="$OUT/$TAG.json" "/opt/bench/app/benchmarks/$SCRIPT" > "$OUT/$TAG.log" 2>&1
echo "k6 exit $?" >> "$OUT/$TAG.log"
aws s3 cp "$OUT/$TAG.json" "s3://$BUCKET/$RESULTS_PREFIX/$TAG.json"
aws s3 cp "$OUT/$TAG.log" "s3://$BUCKET/$RESULTS_PREFIX/$TAG.log"
