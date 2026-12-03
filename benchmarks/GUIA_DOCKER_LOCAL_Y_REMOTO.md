# Guía de Ejecución con Docker Compose (MySQL 8 / PostgreSQL 16)
## Entorno Local (Docker) y Remoto (AWS EC2) — MicroFrameworkAPY v1.0.0

Este paquete incluye **Docker Compose preconfigurado** con perfiles independientes para **MySQL 8.0** y **PostgreSQL 16**. Para reproducir el experimento remoto usa MySQL 8.0 también en local. Los límites son 1 CPU y 400 MB por servidor API, y 1 CPU y 450 MB para la base de datos. Incluye una imagen Python 3.11 y el contenedor oficial `grafana/k6:latest`.

El escenario CRUD crea, consulta, actualiza con `PUT`, modifica parcialmente con `PATCH` y elimina cada orden, verificando los estados y valores devueltos. Los resultados se identifican como `crud_full`; los niveles de k6 siguen siendo 50, 100 y 200 VUs, con cada servidor configurado a un hilo.

---

## 1. Preparación rápida (2 pasos)

1. Clona el repositorio y coloca la carpeta `benchmarks/` descomprimida en la raíz:
   ```bash
   git clone https://github.com/tesisDrHerman/MicroFrameworkAPY.git
   cd MicroFrameworkAPY
   cp benchmarks/.env.example benchmarks/.env
   ```
2. Verifica que Docker y Docker Compose v2 estén activos:
   ```bash
   docker --version && docker compose version
   ```

---

## 2. Ejecución automatizada en Local (MySQL o PostgreSQL)

* **Prueba piloto rápida (15 s por escenario, 1 repetición) con MySQL 8:**
  ```bash
  DB_ENGINE=mysql RUNS=1 VUS_LIST="50" ECHO_DURATION="15s" CRUD_DURATION="15s" bash benchmarks/run_docker_benchmarks.sh
  ```
* **Corrida definitiva con MySQL 8 (3 repeticiones + IC 95%):**
  ```bash
  DB_ENGINE=mysql bash benchmarks/run_docker_benchmarks.sh
  ```
* **Corrida definitiva con PostgreSQL 16 (3 repeticiones + IC 95%):**
  ```bash
  DB_ENGINE=postgres bash benchmarks/run_docker_benchmarks.sh
  ```

Al terminar, se genera `results_mysql_docker_export.zip` (o `results_postgres_docker_export.zip`) con `summary_for_manuscript.csv`, `benchmark_versions.txt`, `radon_maintainability.txt`, todos los `*_summary.json` de k6 y los CSV de `docker stats` (CPU % y RAM MB por segundo).

---

## 3. Ejecución remota (AWS EC2)

La réplica remota ya no usa esta guía. El flujo completo (instancias EC2 `t3.micro`, IAM, orquestador `orchestrate_bench.sh` y descarga de resultados) está en la **[Guía de reproducibilidad AWS](aws/REPRODUCIBILIDAD.md)**. Las contraseñas de MySQL se pasan por variables de entorno (`DB_PASS`, `ROOT_PASS`), nunca fijas en los scripts.

Este documento cubre solo la ejecución local con Docker Compose. Para el piloto local, define las contraseñas en `benchmarks/.env` (no en el repositorio).
