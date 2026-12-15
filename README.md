<div align="center">

# ⚡ APY (Asynchronous Python API Framework)
### Micro-framework web asíncrono de alto rendimiento para la generación automatizada de APIs RESTful en Python

[![Python version](https://img.shields.io/badge/Python-3.11%20%7C%203.12-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![SQLAlchemy](https://img.shields.io/badge/ORM-SQLAlchemy%202.0-D71F00?logo=sqlalchemy&logoColor=white)](https://www.sqlalchemy.org/)
[![OpenAPI](https://img.shields.io/badge/OpenAPI-3.0.3%20%2F%20Swagger-85EA2D?logo=swagger&logoColor=black)](https://swagger.io/)
[![CI](https://github.com/tesisDrHerman/MicroFrameworkAPY/actions/workflows/ci.yml/badge.svg)](https://github.com/tesisDrHerman/MicroFrameworkAPY/actions/workflows/ci.yml)
[![Tests Passing](https://img.shields.io/badge/Tests-41%20tests-brightgreen?logo=pytest&logoColor=white)](tests/run_tests.py)
[![Packaging](https://img.shields.io/badge/Packaging-PEP%20517%20%2F%20621-blue?logo=pypi&logoColor=white)](pyproject.toml)
[![UAS FIM](https://img.shields.io/badge/Institución-UAS%20Facultad%20de%20Ingeniería%20Mochis-002F6C)](https://fim.uas.edu.mx/)

<p align="center">
  <b>APY</b> es un micro-framework web de ultra-bajo consumo de recursos y alta concurrencia diseñado para desacoplar a las APIs RESTful de las capas pesadas tradicionales de WSGI/ASGI. Implementa un servidor HTTP nativo basado en <b>sockets TCP no bloqueantes</b> y <b>selectores I/O multiplexados</b>, incorporando un <b>motor de reflexión relacional</b> capaz de inspeccionar bases de datos completas y generar endpoints CRUD listos para producción con documentación interactiva OpenAPI 3.0 / Swagger en segundos.
</p>

[Características principales](#-características-principales) •
[Arquitectura del sistema](#-arquitectura-del-sistema) •
[Benchmarks de rendimiento](#-benchmarks-de-rendimiento) •
[Reproducibilidad del experimento](#-reproducibilidad-del-experimento) •
[Instalación y empaquetado](#-instalación-y-empaquetado) •
[Guía de uso](#-guía-de-uso) •
[Suite de pruebas automatizadas](#-suite-de-pruebas-automatizadas) •
[Control de cambios](#-control-de-cambios) •
[Equipo de investigación](#-equipo-de-investigación-y-colaboradores) •
[Licencia](#-licencia) •
[Cómo citar](#-cómo-citar)

</div>

---

## 🚀 Características principales

* **Servidor HTTP nativo con sockets asíncronos y motor opcional `async-http`:** comunicación directa a nivel de transporte (`socket.socket` y `selectors.DefaultSelector`) en `server.py`, con opción de motor de alto rendimiento basado en `uvloop` y `httptools` en `server_async.py` (`engine="async-http"` en Linux/macOS).
* **Concurrencia multihilo y sesiones seguras por hilo:** pool de trabajadores configurable (`threads`, `set_threads()`, flags `--threads` / `--ask-threads`) con aislamiento de sesiones de base de datos por hilo (`ThreadSafeSession` en `generator.py`).
* **Conexiones persistentes HTTP/1.1 Keep-Alive:** soporte nativo de reutilización de sockets abiertos en el bucle multiplexado (`Connection: keep-alive`), reduciendo la latencia de re-negociación TCP hasta en un 40%.
* **Rutas dinámicas y decoradores intuitivos:** captura canónica de parámetros en la ruta (`/recurso/{id}`) y decoradores Python `@router.get`, `@router.post`, `@router.put`, `@router.delete` y `@router.patch`.
* **Canalización extensible de middlewares:** interfaz `BaseMiddleware` con métodos `process_request` y `process_response` para autenticación, auditoría, control de tasa o enriquecimiento de cabeceras.
* **Serialización JSON acelerada:** adaptador inteligente de serialización con detección automática de `orjson` / `ujson` y fallback transparente a la librería estándar `json`.
* **Parseo robusto de parámetros:** decodificación defensiva de parámetros de consulta (*query string*) y variables de ruta inmune al orden o ausencia de argumentos mediante `urllib.parse.parse_qs`.
* **Generador automático de CRUD por reflexión:** inspecciona esquemas relacionales vía SQLAlchemy 2.0 y genera endpoints completos (`GET`, `GET by ID`, `POST`, `PUT`, `DELETE`, `PATCH`) en tiempo de ejecución con resolución optimizada de llaves foráneas.
* **Compatibilidad multi-SGBD nativa:** soporte directo para SQLite (archivos locales y memoria `sqlite:///:memory:`), MySQL, MariaDB, PostgreSQL, Oracle y Microsoft SQL Server.
* **Documentación interactiva OpenAPI 3.0.3:** generación dinámica de esquemas OpenAPI 3.0.3 (`components.schemas`, `requestBody` y `responses`) servida en Swagger UI en `/swagger`.
* **Empaquetado moderno PEP 517 / 621:** distribución estándar vía `pyproject.toml` instalable con `pip`, incluyendo perfiles modulares opcionales (`fast`, `mysql`, `postgres`, `all`).
* **Seguridad defensiva integrada:** protección nativa contra inyecciones de salto de directorio (CWE-22 / LFI) en archivos estáticos y sanitización de peticiones malformadas (CWE-20).

---

## 🏛️ Arquitectura del sistema

El framework opera bajo un diseño modular desacoplado estructurado en capas cardinales:

```mermaid
flowchart TD
    Client["🌐 Cliente HTTP / SPA / móvil"] -->|Petición TCP / HTTP 1.1 Keep-Alive| Layer1["1. Capa de red y transporte\n(server.py Selectors / server_async.py uvloop)"]
    Layer1 -->|Pool de hilos / Worker Threads| Middleware["2. Canalización de Middleware\n(BaseMiddleware.process_request)"]
    Middleware -->|Petición autorizada / procesada| Layer2["3. Capa de enrutamiento y despacho\n(router.py / URL Dynamic Dispatcher)"]
    Layer2 -->|Ruta dinámica decorada /recurso/:id| Handlers["Controladores de usuario / decoradores @router"]
    Layer2 -->|Ruta autogenerada por esquema| Layer3["4. Motor de reflexión y generador CRUD\n(generator.py / ThreadSafeSession + SQLAlchemy 2.0)"]
    Layer3 -->|Inspección y consultas SQL| DB[("🗄️ Base de datos relacional\n(SQLite / MySQL / PostgreSQL / Oracle / MSSQL)")]
    Layer2 -->|Petición a /swagger o /swagger_json| Layer4["5. Documentación interactiva OpenAPI 3.0.3\n(swagger.py / Swagger UI)"]
    Handlers --> MiddlewareResp["Canalización de respuesta\n(BaseMiddleware.process_response)"]
    Layer3 --> MiddlewareResp
    MiddlewareResp --> Layer1
```

---

## 📊 Benchmarks de rendimiento (AWS)

Los resultados de esta sección provienen de una única campaña reproducible en AWS EC2, con **MySQL 8.0** como base de datos y la herramienta **Grafana k6** como generador de carga. Se ejecutaron **3 corridas por punto** y **0% de errores** en todas las corridas. Los valores son media ± intervalo de confianza al 95% (IC95).

Los datos completos están en `results_backup/summary_for_manuscript.csv` (24 filas) y se generan con `benchmarks/analyze_results.py`.

### CRUD completo (peticiones por segundo, flujo de 8 peticiones por iteración)

| Usuarios virtuales | APY | FastAPI | Flask |
|:---:|:---:|:---:|:---:|
| 50 | **218.42 ± 3.80** | 203.61 ± 8.31 | 177.19 ± 4.33 |
| 100 | **217.12 ± 8.11** | 204.71 ± 2.84 | 178.96 ± 5.31 |
| 200 | **216.94 ± 8.38** | 205.82 ± 3.97 | 178.26 ± 2.32 |

A 100 usuarios virtuales, la latencia media es de **447.81 ms** para APY, **474.39 ms** para FastAPI y **543.06 ms** para Flask (p95: 846.78, 852.80 y 933.27 ms).

### Eco (peticiones por segundo a 100 usuarios virtuales)

| Método HTTP | APY | FastAPI | Flask |
|:---:|:---:|:---:|:---:|
| GET | **12 692** | 3 818 | 1 255 |
| POST | **10 634** | 3 403 | 1 203 |
| PUT | **12 598** | 3 881 | 1 262 |
| DELETE | **12 578** | 3 862 | 1 258 |
| PATCH | **12 633** | 3 817 | 1 241 |

Latencia media aproximada en eco (GET): APY 7.6 ms, FastAPI 25 ms, Flask 77 ms.

---

## 🔁 Reproducibilidad del experimento

El entorno de AWS, el protocolo de carga, los pasos para replicar el experimento, las verificaciones realizadas y las limitaciones conocidas están en la **[Guía de reproducibilidad AWS](benchmarks/aws/REPRODUCIBILIDAD.md)**.

Resumen: dos instancias `t3.micro` (2 vCPU, 1 GiB RAM) con Ubuntu 24.04 en `us-east-2`, MySQL 8.0 y k6, con acceso por SSM. Cada framework se ejecuta con `benchmarks/aws/scripts/orchestrate_bench.sh`, sin interacción.

---



## 💻 Instalación y empaquetado

### Requisitos previos
* **Python 3.11** o superior instalado en el sistema.
* Gestor de paquetes `pip` y soporte de entornos virtuales `venv`.

### 1. Clonar el repositorio
```bash
git clone https://github.com/tesisDrHerman/MicroFrameworkAPY.git
cd MicroFrameworkAPY
```

### 2. Crear y activar entorno virtual
En Windows:
```powershell
python -m venv venv
.\venv\Scripts\activate
```

En Linux / macOS:
```bash
python3 -m venv venv
source venv/bin/activate
```

### 3. Instalación estándar o en modo desarrollo

Instalación estándar con dependencias base:
```bash
pip install -e .
```

Instalación con perfiles opcionales de aceleración y bases de datos:
```bash
# Con acelerador de serializacion rapida (orjson):
pip install ".[fast]"

# Motor HTTP opcional (Linux/macOS):
pip install ".[async-http]"

# Con todos los controladores y conectores de bases de datos:
pip install ".[all]"

# O tradicionalmente mediante requirements.txt:
pip install -r requirements.txt
```

El motor `selector` sigue siendo el predeterminado. Para usar el motor opcional,
inicie con `api.run(engine="async-http")`; en el benchmark configure
`APY_HTTP_ENGINE=async-http` y registre el motor en los resultados. Este motor
requiere `uvloop` y `httptools`, y no está disponible en Windows. Limita el cuerpo
a `Server.MAX_REQUEST_SIZE`, las cabeceras a 64 KiB y las peticiones canalizadas
pendientes a 16 por conexión. Los controladores síncronos se ejecutan en el
bucle con `threads=1` o en el pool configurado con más hilos.

### 4. Iniciar el servidor
```bash
python main.py
```
El servidor quedará a la escucha en `http://127.0.0.1:4201`.  
Podrás acceder a la documentación interactiva OpenAPI 3.0 en:
👉 **`http://127.0.0.1:4201/swagger`**

---

## 📖 Guía de uso

### Ejemplo 1: rutas dinámicas y decoradores intuitivos
Puedes definir rutas RESTful con parámetros dinámicos `{variable}` y decoradores directos:

```python
from server import Server, Router, Http_status

api = Server(HOST="127.0.0.1", PORT=4201, SHOW_URLS=True)
router = Router()
status = Http_status()

# Ruta estandar
@router.get("/api/v1/saludo")
def obtener_saludo(request):
    return {
        "status": status.HTTP_200_OK,
        "body": {
            "mensaje": "Bienvenido a APY Micro-Framework",
            "protocolo": "HTTP/1.1 Keep-Alive"
        }
    }

# Ruta dinamica con parametro en URL
@router.get("/api/v1/usuarios/{id}")
def obtener_usuario(request):
    usuario_id = request.params.get("id")
    # Los query params se combinan automaticamente (?detalle=true)
    detalle = request.params.get("detalle", "false")
    return {
        "status": status.HTTP_200_OK,
        "body": {
            "usuario_id": usuario_id,
            "mostrar_detalle": detalle,
            "nombre": f"Usuario {usuario_id}"
        }
    }

# Ruta POST recibiendo JSON en el cuerpo
@router.post("/api/v1/usuarios")
def crear_usuario(request):
    datos = request.body
    return {
        "status": status.HTTP_201_CREATED,
        "body": {
            "resultado": "Usuario registrado exitosamente",
            "datos": datos
        }
    }

api.router.add_router(router)
api.run()
```

### Ejemplo 2: canalización de middlewares personalizada
Puedes crear interceptores de peticiones y respuestas extendiendo `BaseMiddleware`:

```python
import time
from server import Server, Router, Http_status, BaseMiddleware

class AuditoriaMiddleware(BaseMiddleware):
    def process_request(self, request):
        # Medir tiempo de inicio o validar encabezados de autorizacion
        request._tiempo_inicio = time.time()
        
        # Opcional: cortocircuito temprano si falta autenticacion
        token = request.headers.get("Authorization")
        if request.url.startswith("/admin") and not token:
            status = Http_status()
            return {
                "status": status.HTTP_401_UNAUTHORIZED,
                "body": {"error": "Credenciales requeridas"}
            }
        return None  # Continuar el flujo normal

    def process_response(self, request, response):
        # Inyectar cabeceras adicionales o registrar metricas
        tiempo_total = (time.time() - getattr(request, "_tiempo_inicio", time.time())) * 1000
        print(f"[{request.method}] {request.url} procesado en {tiempo_total:.2f} ms")
        return response

api = Server(HOST="127.0.0.1", PORT=4201)
api.add_middleware(AuditoriaMiddleware())
```

### Ejemplo 3: generación automática de CRUD con SQLite en memoria
Prueba el generador reflexivo de forma inmediata sin dependencias de bases de datos externas:

```python
from server import Server
from generator import Database, Generator
import sqlalchemy as sa

api = Server(HOST="127.0.0.1", PORT=4201)

# 1. Conectar a SQLite en memoria
db = Database(database=":memory:", db_type="sqlite/memory")

# 2. Crear una tabla de prueba en el motor
with db.engine.begin() as conn:
    conn.execute(sa.text("""
        CREATE TABLE articulos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            titulo VARCHAR(100) NOT NULL,
            precio FLOAT NOT NULL
        )
    """))
    conn.execute(sa.text("INSERT INTO articulos (titulo, precio) VALUES ('Laptop', 12500.0)"))

# 3. Generar automaticamente todos los endpoints CRUD
gen = Generator()
rutas_crud = gen.build_all(
    database=db,
    prefix="api",
    ask_for_tables=False,
    ask_for_methods=False
)

api.router.add_router(rutas_crud)
api.run()
```

### Ejemplo 4: concurrencia multihilo y selección de motor HTTP
Puedes configurar el número de hilos de trabajo tanto al instanciar el servidor como al ejecutarlo (o por línea de comandos con `--threads 8`), así como habilitar el motor opcional `async-http` en Linux/macOS:

```python
from server import Server

# Inicializar servidor con pool de 8 hilos de trabajo
api = Server(HOST="0.0.0.0", PORT=4201, threads=8)

# Reconfigurar hilos dinámicamente si se requiere
api.set_threads(4)

# Iniciar con motor predeterminado (selector) o con engine="async-http" (uvloop + httptools)
api.run(threads=4, engine="selector")
```

Al arrancar, el generador creará instantáneamente los endpoints listos para producción:
* `GET /api/articulos/` - Listado paginado de registros.
* `GET /api/articulos/{id}` - Consulta de registro por llave primaria.
* `POST /api/articulos/` - Creación de nuevo registro con validación de tipos.
* `PUT /api/articulos/{id}` - Actualización de campos existentes.
* `DELETE /api/articulos/{id}` - Eliminación física del registro.
* `PATCH /api/articulos/{id}` - Actualización parcial de campos.

---

## 🧪 Suite de pruebas automatizadas

El proyecto incluye una suite completa de pruebas unitarias y de integración que validan los componentes del núcleo, seguridad y rendimiento:

```bash
python tests/run_tests.py
```

### Cobertura de las pruebas automatizadas (41 pruebas unitarias e integración)
* **Seguridad y mitigación de vulnerabilidades:**
  * Detección y bloqueo de salto de directorio (*path traversal* / LFI - CWE-22).
  * Mitigación de inyecciones de byte nulo en peticiones estáticas.
  * Resiliencia y parseo defensivo de peticiones HTTP malformadas y cuerpos fragmentados (CWE-20).
* **Protocolo de transporte, concurrencia y red:**
  * Conexiones persistentes HTTP/1.1 Keep-Alive con cabeceras normalizadas.
  * Configuración del pool de trabajadores multihilo (`threads` / `set_threads`) y modo monohilo.
  * Selección y validación del motor opcional `async-http` (`uvloop` y `httptools` en entornos compatibles).
  * Formateo estricto de terminadores de línea CRLF (`\r\n`) conforme a RFC 7230.
  * Cabeceras de control de acceso CORS según estándares W3C.
  * Mapeo de parámetros nombrados en URLs inmune al orden de envío.
  * Serialización y deserialización rápida con adaptador acelerador JSON.
* **Documentación interactiva OpenAPI 3.0.3:**
  * Cumplimiento estricto del estándar OpenAPI 3.0.3 y metadatos de servidores.
  * Mapeo automático de cuerpos de petición a `requestBody` (`application/json`).
  * Generación de esquemas de respuesta en `components.schemas`.
* **Enrutamiento dinámico y middlewares:**
  * Aislamiento de colecciones de rutas por instancia de router.
  * Captura de variables en la URL (`/recurso/{id}` y anidadas `/catalogo/{categoria}/{item_id}`).
  * Decoradores canónicos `@router.get`, `@router.post`, `@router.put`, etc.
  * Canalización de middlewares con soporte de cortocircuito temprano y enriquecimiento de respuestas.
* **Persistencia, seguridad por hilo y reflexión:**
  * Soporte nativo para SQLite y SQLite en memoria (`sqlite:///:memory:`), y codificación segura de credenciales MySQL.
  * Validación de tipos nativos y mapeo bidireccional de esquemas SQL.
  * Ciclo de vida CRUD completo, reutilización segura de sentencias, llaves foráneas e integridad de parámetros en actualizaciones (`ThreadSafeSession`).

---

## 📝 Control de cambios

### 2026-12-04 — Release v1.1.0

* Primer release publicado del proyecto (`v1.1.0`), con la versión del paquete actualizada en `pyproject.toml`.
* Incorporación de Alan David Ramírez Noriega a la lista de autores y actualización de la cita (APA y BibTeX).
* Resultados finales de rendimiento y protocolo de replicación disponibles en `benchmarks/aws/`.

### 2026-12-03 — Benchmarks reproducibles en AWS

* Los resultados de rendimiento se regeneraron en AWS (us-east-2, 2 × `t3.micro`, MySQL 8.0, k6) con 3 corridas por punto y 0% de errores. Se reemplazaron las tablas de OCI y de la máquina local.
* Scripts, plantillas IAM y protocolo de ejecución publicados en `benchmarks/aws/` para replicar el experimento.

### 2026-12-02 — Optimización y preparación de benchmarks

* Optimización del servidor HTTP: reutilización de metadatos y firmas, reducción de operaciones de archivos y envío de respuestas en una sola operación.
* Incorporación del motor HTTP opcional `async-http` con `uvloop` y `httptools`, conservando `selector` como motor predeterminado.
* Reutilización de sentencias CRUD y consultas de llaves foráneas, manteniendo el cierre de sesión por petición.
* Ajustes de configuración, cargas y análisis de benchmarks para la comparación con FastAPI y Flask.
* Nuevas pruebas de protocolo, CRUD y selección del motor. Commit: `4bf1252`.

### 2026-11-23 — Concurrencia y paridad de benchmarks

* Incorporación de un pool de trabajadores, configuración de hilos y sesiones de base de datos aisladas por hilo.
* Ajustes de paridad en los benchmarks. Commit: `82d754b`.

### 2026-11-20 — Correcciones y pruebas reproducibles

* Corrección de fugas de sockets y del procesamiento de cuerpos PUT/PATCH.
* Incorporación de una suite reproducible de benchmarks. Commit: `16d8b3f`.

### 2026-11-06 — Funcionalidades, seguridad y rendimiento

* Empaquetado del proyecto, rutas dinámicas y middlewares. Commit: `1da9ba7`.
* Conexiones persistentes, serialización JSON acelerada y mejoras en parámetros de consulta. Commit: `cd33453`.
* Generación de documentación OpenAPI 3.0.3 y pruebas asociadas. Commit: `d00f516`.
* Optimización del generador y soporte nativo para SQLite. Commit: `ead3d37`.
* Protección de archivos estáticos frente a rutas externas al directorio permitido. Commit: `ebc41a9`.
* Integración continua mediante GitHub Actions. Commit: `b932458`.

### 2026-11-05 — Publicación inicial documentada

* Publicación inicial del framework con documentación y créditos. Commit: `ff24695`.

---

## 👥 Equipo de investigación y colaboradores

Este proyecto es el resultado del trabajo de investigación y desarrollo científico gestado en el seno de la Licenciatura en Ingeniería de Software de la Facultad de Ingeniería Mochis (FIM), perteneciente a la Universidad Autónoma de Sinaloa (UAS):

| Colaborador | Rol en el proyecto | Afiliación institucional |
|---|---|---|
| **Dr. Herman Geovany Ayala Zúñiga** | Director / asesor de investigación y representante común | Universidad Autónoma de Sinaloa (FIM) |
| **Ing. Jesús Emmanuel Hernández Sinsel** | Desarrollador principal y autor sustentante | Universidad Autónoma de Sinaloa (FIM) |
| **Dr. Yobani Martínez Ramírez** | Profesor investigador / codirector de tesis | Universidad Autónoma de Sinaloa (FIM) |
| **Dr. Alan David Ramírez Noriega** | Colaborador | Universidad Autónoma de Sinaloa (FIM) |

---

## 📜 Vinculación académica

* **Tesis de grado:** *"Micro-Framework Web para la creación de APIs RESTFUL de alto rendimiento en Python"*, sustentada por el **Ing. Jesús Emmanuel Hernández Sinsel** bajo la dirección del **Dr. Herman Geovany Ayala Zúñiga** y la codirección del **Dr. Yobani Martínez Ramírez**.
* **Dictamen académico:** Aprobado por la Comisión de Titulación de la Facultad de Ingeniería Mochis el **28 de mayo de 2025**.

---

## 📄 Licencia

Este proyecto se distribuye bajo los términos de la **Licencia MIT**. Consulta el archivo [LICENSE](LICENSE) para mayores detalles sobre permisos de uso, distribución y modificación en entornos académicos y comerciales.

---

## 📚 Cómo citar

Si utilizas este proyecto, su arquitectura o los datos de rendimiento en investigaciones, tesis o artículos científicos, por favor cita este trabajo mediante cualquiera de los siguientes formatos:

### Formato APA (7.ª edición)

> Ayala Zúñiga, H. G., Hernández Sinsel, J. E., Figueroa Pérez, J. F., Martínez Ramírez, Y., & Ramírez Noriega, A. D. (2026). *Micro-framework web para la creación de APIs RESTful de alto rendimiento en Python*. Facultad de Ingeniería Mochis, Universidad Autónoma de Sinaloa. GitHub: https://github.com/tesisDrHerman/MicroFrameworkAPY

### Formato BibTeX

```bibtex
@software{ayala2025apy,
  author       = {Ayala Z{\'u}{\~n}iga, Herman Geovany and Hern{\'a}ndez Sinsel, Jes{\'u}s Emmanuel and Figueroa P{\'e}rez, Juan Francisco and Mart{\'i}nez Ram{\'i}rez, Yobani and Ram{\'i}rez Noriega, Alan David},
  title        = {{APY: Micro-framework web as{\'i}ncrono de alto rendimiento para la generaci{\'o}n automatizada de APIs RESTful en Python}},
  year         = {2026},
  publisher    = {GitHub},
  version      = {1.1.0},
  url          = {https://github.com/tesisDrHerman/MicroFrameworkAPY}
}
```
