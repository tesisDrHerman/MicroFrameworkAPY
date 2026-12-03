# Guía Detallada de Ejecución (Local y Remoto en AWS EC2)
## Paquete de Benchmarking Reproducible — MicroFrameworkAPY v1.0.0

Esta guía permite ejecutar en **un solo flujo automatizado** toda la batería experimental diseñada para responder a las observaciones mayores y menores del Revisor 1 (Obs. 2, 3, 4, 5, 6, 7, 10 y Menor 2–3) sobre [tesisDrHerman/MicroFrameworkAPY](https://github.com/tesisDrHerman/MicroFrameworkAPY).

---

## 1. Contenido del paquete

Al clonar el repositorio, la carpeta `benchmarks/` ya viene en la raíz; no hace falta descomprimir ningún paquete:

```text
MicroFrameworkAPY/
├── server.py
├── router.py
├── generator.py
├── tests/
└── benchmarks/
    ├── GUIA_EJECUCION_LOCAL_Y_REMOTO.md
    ├── requirements_bench.txt
    ├── schema_seed.py          # Crea esquema relacional (categories, users, orders) con 10,000 registros
    ├── bench_apy.py            # Servidor APY v1.0.0 (Echo + CRUD auto-generado con SQLAlchemy)
    ├── bench_fastapi.py        # Servidor equivalente FastAPI + Pydantic v2 + SQLAlchemy 2.0
    ├── bench_flask.py          # Servidor equivalente Flask + SQLAlchemy 2.0
    ├── k6_echo.js              # Escenario E1: 5 verbos HTTP Echo (warm-up 30s + medición)
    ├── k6_crud.js              # Ciclo CRUD persistente (POST, GET, PUT, PATCH, DELETE)
    ├── monitor_resources.py    # Escenario E3: Monitor 1 Hz de CPU %, RAM RSS (MB), sockets e hilos
    ├── run_benchmarks.sh       # Orquestador automático Linux / Ubuntu / macOS
    ├── run_benchmarks.ps1      # Orquestador automático Windows 11 (PowerShell)
    └── analyze_results.py      # Consolida JSON/CSV con IC 95% en summary_for_manuscript.csv
```

---

## 2. Requisitos previos

1. **Python 3.11 o 3.12** (usar exactamente la misma versión en local y en remoto).
2. **Grafana k6** ([documentación oficial](https://grafana.com/docs/k6/latest/set-up/install-k6/)):
   * **Ubuntu:**
     ```bash
     sudo gpg -k
     sudo gpg --no-default-keyring --keyring /usr/share/keyrings/k6-archive-keyring.gpg --keyserver hkp://keyserver.ubuntu.com:80 --recv-keys C5AD17C747E3415A3642D57D77C6C491D6AC1D69
     echo "deb [signed-by=/usr/share/keyrings/k6-archive-keyring.gpg] https://dl.k6.io/deb stable main" | sudo tee /etc/apt/sources.list.d/k6.list
     sudo apt-get update && sudo apt-get install -y k6
     ```
   * **Windows 11 (PowerShell como Administrador):**
     ```powershell
     winget install k6 --source winget
     ```
3. **Base de datos para E2:** Para reproducir el experimento remoto usa **MySQL 8.0** tanto en local como en remoto. MariaDB de XAMPP puede usarse para un **piloto funcional local**, pero sus resultados no son equivalentes a los de MySQL 8.0 y no deben mezclarse con los resultados definitivos. Crea previamente una base dedicada y un usuario con permisos para crear, eliminar y modificar sus tablas. Los ejecutores locales usan `DB_TYPE=mysql`, `DB_HOST=127.0.0.1`, `DB_PORT=3306`, `DB_NAME=bench_apy`, `DB_USER=root` y `DB_PASS` vacío por defecto; configura las variables para tu instalación antes de ejecutar. `DB_URL` se genera a partir de esos valores; si se define manualmente, debe coincidir con todos ellos. La siembra **elimina y vuelve a crear** las tablas `orders`, `users` y `categories` de la base seleccionada: no uses una base con datos que deban conservarse. Las pruebas unitarias SQLite siguen siendo independientes del experimento.

**Protocolo CRUD actualizado:** cada iteración crea una orden, la consulta, la reemplaza con `PUT`, aplica una modificación parcial con `PATCH`, la elimina y confirma que la consulta posterior responda `404`. El calentamiento solo lee registros sembrados. Los servidores se fijan en un hilo de ejecución; k6 conserva los niveles de 50, 100 y 200 VUs. Los resultados nuevos usan el identificador `crud_full` y no deben mezclarse con los resultados históricos de GET/POST.

---

## 3. Ejecución en Entorno Local

### 3.1 Preparación del entorno virtual (Windows o Linux)

```bash
git clone https://github.com/tesisDrHerman/MicroFrameworkAPY.git
cd MicroFrameworkAPY
# (Copia aqui la carpeta benchmarks/ descomprimida)

python3 -m venv .venv
# Linux/macOS:
source .venv/bin/activate
# Windows PowerShell:
# .\.venv\Scripts\Activate.ps1

pip install -e ".[all]"
pip install -r benchmarks/requirements_bench.txt
```

### 3.2 Verificación rápida (prueba piloto de 15 segundos antes de la corrida larga)

Inicia MySQL 8.0 y configura el mismo esquema y parámetros que en remoto. Para un piloto funcional con XAMPP, inicia su servidor MariaDB y usa los mismos parámetros de conexión con `DB_TYPE=mysql`; verifica su versión con `C:\xampp\mysql\bin\mysql.exe --version` y mantén los resultados separados. Como alternativa para MySQL 8.0, utiliza Docker Compose y sus credenciales de `benchmarks/.env`:

```bash
docker compose -f benchmarks/docker-compose.yml --env-file benchmarks/.env --profile mysql up -d mysql
export DB_TYPE=mysql DB_HOST=127.0.0.1 DB_PORT=3306 DB_NAME=bench_apy DB_USER=bench_user
export DB_PASS="LA_CLAVE_CONFIGURADA_EN_MYSQL"
```

En PowerShell configura las mismas variables con `$env:DB_TYPE = "mysql"`, `$env:DB_HOST = "127.0.0.1"`, `$env:DB_PORT = "3306"`, `$env:DB_NAME = "bench_apy"`, `$env:DB_USER = "bench_user"` y `$env:DB_PASS = "LA_CLAVE_CONFIGURADA_EN_MYSQL"`. Espera a que MySQL esté listo. Si se usa otro puerto publicado o valores distintos en `.env`, ajusta las variables en consecuencia. No es necesario definir `DB_URL`.

Antes de lanzar la batería completa, valida que los 3 servidores arranquen y respondan correctamente:

```bash
# En Linux/macOS:
RUNS=1 VUS_LIST="50" ECHO_DURATION="15s" CRUD_DURATION="15s" bash benchmarks/run_benchmarks.sh
```

### 3.3 Corrida definitiva en Local (3 repeticiones + IC 95%)

* **En Linux / macOS:**
  ```bash
  bash benchmarks/run_benchmarks.sh
  ```
* **En Windows 11 (PowerShell):**
  ```powershell
  powershell -ExecutionPolicy Bypass -File benchmarks\run_benchmarks.ps1
  ```
* **Configuración alternativa con MySQL local:**
  ```bash
  export DB_TYPE="mysql"
  export DB_HOST="127.0.0.1"
  export DB_PORT="3306"
  export DB_NAME="bench_apy"
  export DB_USER="root"
  export DB_PASS="tu_password"
  unset DB_URL
  bash benchmarks/run_benchmarks.sh
  ```

Al finalizar se generará **`results_export.zip`** con `summary_for_manuscript.csv`, `benchmark_versions.txt`, `radon_maintainability.txt`, todos los `*_summary.json` y los CSV de recursos.

---

## 4. Ejecución en Entorno Remoto (AWS EC2)

La réplica remota se ejecuta con dos instancias EC2 `t3.micro` (servidor y cliente). El procedimiento completo está en la **[Guía de reproducibilidad AWS](../aws/REPRODUCIBILIDAD.md)**, que cubre la creación de instancias y permisos IAM, la preparación con `setup_host.sh`, la ejecución sin interacción con `orchestrate_bench.sh apy|fastapi|flask` y la descarga de `<framework>_results.zip` desde S3.

Las contraseñas de MySQL se pasan como variables de entorno (`DB_PASS`, `ROOT_PASS`) al orquestador. No se fijan en los scripts.

Las corridas remotas deben ejecutarse con los mismos parámetros para los tres frameworks (100 VUs en echo, 50/100/200 VUs en CRUD, 3 repeticiones). Cualquier cambio de parámetros invalida la comparación con los resultados publicados.


---

## 5. Qué subir al chat al terminar

Sube **`results_export.zip`** (local, con `run_benchmarks.sh`) y, para AWS, los `apy_results.zip`, `fastapi_results.zip` y `flask_results.zip` generados por `orchestrate_bench.sh`. Con esos archivos generaré automáticamente:
1. Las tablas completas (`Mean`, `P50`, `P95`, `P99`, `IC 95%`, `req/s`, `total requests`, `error %`, `CPU %`, `RAM MB`, `SLOC/CC/MI`).
2. Las gráficas renovadas a 300 dpi con percentiles y bandas de confianza.
3. El manuscrito **Word v2** actualizado con todas las mejoras de `MicroFrameworkAPY v1.0.0` y la **Carta de Respuesta punto por punto al Revisor 1**.
