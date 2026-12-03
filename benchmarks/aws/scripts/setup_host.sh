#!/usr/bin/env bash
# Prepara una instancia de benchmark: descarga el codigo desde S3 e instala herramientas.
# Uso: setup_host.sh server|client
# Variables requeridas: BUCKET. Opcional: AWS_REGION (us-east-2).
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive
export AWS_DEFAULT_REGION=${AWS_REGION:-us-east-2}
ROLE=$1
BUCKET=${BUCKET:?Definir BUCKET}

apt-get update -y -q
apt-get install -y -q unzip curl gnupg ca-certificates

if ! command -v aws >/dev/null 2>&1; then
  cd /tmp
  curl -sSf -o awscliv2.zip https://awscli.amazonaws.com/awscli-exe-linux-x86_64.zip
  unzip -q -o awscliv2.zip
  ./aws/install --update
fi

mkdir -p /opt/bench
aws s3 cp "s3://$BUCKET/apy-bench.zip" /opt/bench/apy-bench.zip
rm -rf /opt/bench/app && mkdir -p /opt/bench/app
unzip -q -o /opt/bench/apy-bench.zip -d /opt/bench/app
test -f /opt/bench/app/benchmarks/k6_echo.js

if ! command -v k6 >/dev/null 2>&1; then
  curl -sSf https://dl.k6.io/key.gpg | gpg --dearmor -o /usr/share/keyrings/k6-archive-keyring.gpg
  echo "deb [signed-by=/usr/share/keyrings/k6-archive-keyring.gpg] https://dl.k6.io/deb stable main" > /etc/apt/sources.list.d/k6.list
  apt-get update -y -q
  apt-get install -y -q k6
fi

if [ "$ROLE" = "server" ]; then
  apt-get install -y -q docker.io python3
  systemctl enable --now docker
  mkdir -p /opt/bench/app/results
  aws s3 cp "s3://$BUCKET/scripts/orchestrate_bench.sh" /opt/bench/orchestrate_bench.sh
  sed -i 's/\r$//' /opt/bench/orchestrate_bench.sh
fi

mkdir -p /opt/bench/out
echo "SETUP_OK $ROLE"
k6 version
aws --version
