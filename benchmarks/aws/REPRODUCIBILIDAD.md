# Reproducibilidad del experimento en AWS

Este documento describe cómo se generaron los resultados de rendimiento de MicroFrameworkAPY, FastAPI y Flask publicados en el [README principal](../../README.md), cómo replicarlos y qué se verificó en el proceso. Los resultados en sí están en la sección de benchmarks del README; aquí está el detalle del método.

---

## 1. Qué se midió

* **Frameworks:** MicroFrameworkAPY v1.0.0 (APY), FastAPI (Pydantic v2 + SQLAlchemy 2.0) y Flask (SQLAlchemy 2.0).
* **Base de datos:** MySQL 8.0 en contenedor, con `innodb_buffer_pool_size=128M` y `performance_schema=OFF`.
* **Generador de carga:** Grafana k6 en una segunda instancia.
* **Escenarios:**
  * **E1 (eco):** GET, POST, PUT, DELETE y PATCH con 100 usuarios virtuales, 150 s por corrida, 3 corridas por método.
  * **E2 y E3 (CRUD):** flujo de 8 peticiones por iteración sobre `/api/orders/*`, con 50, 100 y 200 usuarios virtuales, 180 s por corrida y 3 corridas por nivel. Los estados aceptados son 200, 201 y 404.
* **Estadística:** media ± IC95 sobre las 3 corridas. Se calcula con `benchmarks/analyze_results.py`.

### Protocolo CRUD

Cada iteración crea una orden, la consulta, la reemplaza con `PUT`, aplica una modificación parcial con `PATCH`, la elimina y confirma que una consulta posterior responde `404`. El calentamiento solo lee registros sembrados. Los servidores se fijan en un hilo de ejecución (`APY_THREADS=1`, gunicorn `-w 1 --threads 1`, uvicorn `--workers 1`).

Este protocolo (identificado como `crud_full`) no es el mismo que el de las mediciones locales anteriores de GET/POST. Por eso los resultados locales antiguos no se mezclan con los de AWS.

---

## 2. Entorno

| Componente | Valor |
|---|---|
| Región | us-east-2 |
| Instancias | 2 × `t3.micro` (2 vCPU, 1 GiB RAM), Ubuntu 24.04 LTS |
| Servidor y cliente | Una instancia para el servidor bajo prueba, otra para k6 |
| Red | IP privada dentro de la VPC por defecto |
| Acceso | AWS Systems Manager (SSM). No hay puertos SSH abiertos |
| Swap | 2 GiB por instancia, como respaldo del kernel |
| Docker / Compose | 29.1.3 / 2.40.3 |
| Imagen MySQL | `mysql:8.0` (digest `sha256:7dcddc01…`) |
| Imagen k6 | `grafana/k6@sha256:3d8e5c7f…` |
| ZIP de código | SHA-256 `c8a5de7f…` (`apy-bench.zip`) |

Límites por contenedor, para no superar 1 GiB por instancia:

| Contenedor | CPU | Memoria |
|---|---|---|
| `bench_mysql` | 1.0 | 450 MB |
| Servidor API (APY, FastAPI o Flask) | 1.0 | 400 MB |

Los identificadores exactos de la campaña (IDs de instancia, bucket, IPs, cuenta) no se publican. Cada réplica debe generar los suyos.

---

## 3. Cómo se ejecutó la campaña

1. Se crearon las dos instancias y el rol IAM con los archivos de `benchmarks/aws/iam/`.
2. Se subieron el ZIP del código y los scripts a S3.
3. `setup_host.sh` preparó cada instancia (AWS CLI, k6, Docker, swap y descarga de scripts desde S3).
4. `orchestrate_bench.sh` ejecutó la campaña en el servidor, con las pruebas unitarias y radon solo para APY. Luego lanzó E1, E2 y E3 en el cliente mediante SSM (`run_k6.sh`), monitoreó los contenedores con `monitor_docker_stats.py`, sincronizó los resúmenes a S3 y subió el ZIP final.
5. Los resultados se descargaron, se consolidaron con `analyze_results.py` y se generó `datos/summary_for_manuscript.csv`.
6. Al terminar, se borraron las instancias, el bucket y el rol IAM para evitar costos.

### Historial de corridas

* **Primera campaña de APY en AWS:** se ejecutó sin interacción, se descargaron los resultados y reemplazaron los datos de APY. Se completaron 27 corridas con 0 errores. Después se eliminaron los recursos.
* **Dataset consistente:** se regeneró `datos/summary_for_manuscript.csv` y `datos/entregable_validado_manuscrito.csv` solo con datos de AWS (`resultados_aws_20261201\merged\`, 24 filas). Los archivos anteriores se respaldaron en `respaldo_antes_consistente_aws_20261203\`.
* **Respaldos:** se conservaron todos los datos previos, incluidos los locales (`results_backup\`) y los de OCI, para poder verificarlos. Solo los datos de AWS entran en el concentrado final.

### Resultados

| Métrica | APY | FastAPI | Flask |
|---|---|---|---|
| CRUD rps, 50 VU | 218.42 ± 3.80 | 203.61 ± 8.31 | 177.19 ± 4.33 |
| CRUD rps, 100 VU | 217.12 ± 8.11 | 204.71 ± 2.84 | 178.96 ± 5.31 |
| CRUD rps, 200 VU | 216.94 ± 8.38 | 205.82 ± 3.97 | 178.26 ± 2.32 |
| Eco GET rps, 100 VU | 12 692 | 3 818 | 1 255 |
| CRUD latencia media, 100 VU | 447.81 ms | 474.39 ms | 543.06 ms |
| CRUD p95, 100 VU | 846.78 ms | 852.80 ms | 933.27 ms |
| Eco GET latencia media, 100 VU | 7.6 ms | 25 ms | 77 ms |

APY se ejecuta con `APY_THREADS=1` y `APY_HTTP_ENGINE=selector`.

---

## 4. Verificaciones realizadas

* **Parámetros de k6:** las variables `VUS`, `DURATION`, `METHOD`, `BASE_URL` y `WARMUP` de `k6_echo.js` y `k6_crud.js` coinciden con las que pasa `run_k6.sh`.
* **Puertos y comandos por framework:** se contrastaron con `benchmarks/docker-compose.yml`. APY en 4201, FastAPI en 4202 (uvicorn `--workers 1 --no-access-log`) y Flask en 4203 (gunicorn `-w 1 --threads 1`).
* **Plantillas IAM:** `trust.json` y `bench-policy.json` son JSON válido. Usan marcadores `<BUCKET>`, `<REGION>`, `<ACCOUNT_ID>` y `<CLIENT_INSTANCE_ID>`.
* **Variables de contraseña:** `orchestrate_bench.sh` exige `DB_PASS` y `ROOT_PASS` y no tiene valores por defecto. `docker-compose.yml` y `run_docker_benchmarks.sh` solo usan valores locales por defecto.
* **Fin de línea:** `.gitattributes` fuerza LF en `*.sh`. `setup_host.sh` y `orchestrate_bench.sh` eliminan CR al descargar los scripts.

### Lo que no se verificó

* **Sintaxis de bash:** no hay bash en la máquina de trabajo, así que `orchestrate_bench.sh` y `run_k6.sh` no se probaron con `bash -n`. La primera ejecución en una instancia real es la prueba.
* **`orchestrate_bench.sh` para FastAPI y Flask:** el orquestador es nuevo y reemplaza el driver de 72 corridas que se usó originalmente para esos dos frameworks. Ese driver no está en el repositorio. Las mediciones publicadas de FastAPI y Flask provienen de ese driver.
* **Créditos de CPU de los T3:** los `t3.micro` usan modo ilimitado por defecto, y se pueden generar cargos por créditos excedentes. No se midió ese costo.
* **Código exacto:** `git archive` puede no reproducir un cambio sin confirmar en `htdocs/swagger.json` del ZIP original. Hay que revisar el ZIP antes de volver a empaquetar.

---

## 5. Replicar el experimento

Todos los identificadores (bucket, instancias, IPs) se pasan por variables de entorno o marcadores. No hay valores fijos.

### Requisitos
* Cuenta de AWS con AWS CLI v2 configurado (`aws configure` o `aws login`).
* Cuota para dos instancias `t3.micro` en la región elegida.
* Un bucket S3 único (por ejemplo `microfw-bench-<ACCOUNT_ID>-<REGION>`).
* Un ZIP del código a probar, generado desde el commit deseado:
  ```bash
  git archive --format=zip -o apy-bench.zip <commit>
  ```

### 5.1 Crear el bucket y el rol de instancia
```bash
aws s3 mb s3://$BUCKET --region $REGION
aws iam create-role --role-name microfw-bench-role \
  --assume-role-policy-document file://benchmarks/aws/iam/trust.json
# Reemplazar <BUCKET>, <REGION>, <ACCOUNT_ID> y <CLIENT_INSTANCE_ID> en bench-policy.json antes de aplicarlo
aws iam put-role-policy --role-name microfw-bench-role --policy-name microfw-bench \
  --policy-document file://benchmarks/aws/iam/bench-policy.json
aws iam create-instance-profile --instance-profile-name microfw-bench-role
aws iam add-role-to-instance-profile --instance-profile-name microfw-bench-role --role-name microfw-bench-role
aws iam attach-role-policy --role-name microfw-bench-role --policy-arn arn:aws:iam::aws:policy/AmazonSSMManagedInstanceCore
```

### 5.2 Subir el código y los scripts
```bash
aws s3 cp apy-bench.zip s3://$BUCKET/apy-bench.zip
aws s3 cp benchmarks/aws/scripts/ s3://$BUCKET/scripts/ --recursive
```

### 5.3 Lanzar dos instancias `t3.micro` (Ubuntu 24.04)
Usar el perfil `microfw-bench-role`. Anotar el ID y la IP privada de cada una: `CLIENT_ID` y `SERVER_IP`.

### 5.4 Preparar cada instancia (vía SSM)
```bash
aws ssm send-command --instance-ids <SERVER_ID> --document-name AWS-RunShellScript \
  --parameters 'commands=["BUCKET=<BUCKET> aws s3 cp s3://<BUCKET>/scripts/setup_host.sh /tmp/setup_host.sh && BUCKET=<BUCKET> bash /tmp/setup_host.sh server"]'
aws ssm send-command --instance-ids <CLIENT_ID> --document-name AWS-RunShellScript \
  --parameters 'commands=["BUCKET=<BUCKET> aws s3 cp s3://<BUCKET>/scripts/setup_host.sh /tmp/setup_host.sh && BUCKET=<BUCKET> bash /tmp/setup_host.sh client"]'
```

### 5.5 Ejecutar la campaña (sin interacción)
En el servidor, vía SSM. El primer argumento elige el framework: `apy`, `fastapi` o `flask`.
```bash
aws ssm send-command --instance-ids <SERVER_ID> --document-name AWS-RunShellScript \
  --parameters 'commands=["BUCKET=<BUCKET> CLIENT_ID=<CLIENT_ID> SERVER_IP=<SERVER_IP> DB_PASS=<DB_PASS> ROOT_PASS=<ROOT_PASS> RUNS=3 bash /opt/bench/orchestrate_bench.sh apy"]' \
  --timeout-seconds 7200
```
Usar valores aleatorios propios para `DB_PASS` y `ROOT_PASS`. Repetir con `fastapi` y `flask` para completar la comparativa. Cada ejecución levanta MySQL y el framework elegido, siembra la base de datos, corre E1, E2 y E3 desde el cliente y sube `<framework>_results.zip` a `s3://<BUCKET>/final/`. Los resúmenes de k6 quedan en `s3://<BUCKET>/results/<framework>/`. Las pruebas unitarias y radon solo se ejecutan para APY.

### 5.6 Descargar resultados y limpiar
```bash
aws s3 cp s3://$BUCKET/final/apy_results.zip .
aws s3 cp s3://$BUCKET/final/fastapi_results.zip .
aws s3 cp s3://$BUCKET/final/flask_results.zip .
aws ec2 terminate-instances --instance-ids <SERVER_ID> <CLIENT_ID>
aws s3 rb s3://$BUCKET --force
aws iam remove-role-from-instance-profile --instance-profile-name microfw-bench-role --role-name microfw-bench-role
aws iam delete-instance-profile --instance-profile-name microfw-bench-role
aws iam delete-role-policy --role-name microfw-bench-role --policy-name microfw-bench
aws iam detach-role-policy --role-name microfw-bench-role --policy-arn arn:aws:iam::aws:policy/AmazonSSMManagedInstanceCore
aws iam delete-role --role-name microfw-bench-role
```

### 5.7 Análisis
Con los ZIP descargados, `benchmarks/analyze_results.py` genera las tablas con media e IC95.

> **Fin de línea:** los scripts `.sh` pueden tener CRLF si se editan en Windows. `setup_host.sh` y `orchestrate_bench.sh` los convierten a LF al descargarlos de S3, y `.gitattributes` fuerza LF en el repositorio.

---

## 6. Archivos del experimento

| Archivo | Función |
|---|---|
| `benchmarks/aws/scripts/setup_host.sh` | Instala AWS CLI, k6, Docker y descarga el código y los scripts desde S3 |
| `benchmarks/aws/scripts/orchestrate_bench.sh` | Orquesta la campaña de un framework (`apy`, `fastapi` o `flask`) en el servidor |
| `benchmarks/aws/scripts/run_k6.sh` | Ejecuta una corrida de k6 en el cliente (puerto por `PORT`) y sube el resumen a S3 |
| `benchmarks/aws/iam/trust.json` | Relación de confianza del rol de instancia |
| `benchmarks/aws/iam/bench-policy.json` | Permisos mínimos de S3 y SSM |
| `benchmarks/docker-compose.yml`, `benchmarks/Dockerfile.bench` | Contenedores de servidor, MySQL y límites de recursos |
| `benchmarks/k6_echo.js`, `benchmarks/k6_crud.js` | Escenarios de carga |
| `benchmarks/analyze_results.py`, `benchmarks/monitor_docker_stats.py`, `benchmarks/schema_seed.py` | Análisis, monitoreo y datos iniciales |
| `.gitattributes` | Fuerza LF en `*.sh` |
