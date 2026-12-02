import json as std_json

# Adaptador JSON con aceleracion automatica (fallback a stdlib json)
try:
    import orjson
    def json_dumps(data) -> str:
        try:
            return orjson.dumps(data, option=orjson.OPT_NON_STR_KEYS).decode('utf-8')
        except Exception:
            return std_json.dumps(data, default=str)
    def json_dumps_bytes(data) -> bytes:
        try:
            return orjson.dumps(data, option=orjson.OPT_NON_STR_KEYS)
        except Exception:
            return std_json.dumps(data, default=str).encode('utf-8')
    def json_loads(data):
        return orjson.loads(data)
except ImportError:
    try:
        import ujson as fast_json
        json_dumps = fast_json.dumps
        json_loads = fast_json.loads
    except ImportError:
        import json as std_json
        json_dumps = std_json.dumps
        json_loads = std_json.loads
    def json_dumps_bytes(data) -> bytes:
        return json_dumps(data).encode('utf-8')

import json
import os
import os.path
import socket
import selectors
import threading
from concurrent.futures import ThreadPoolExecutor
import queue
import types
from inspect import signature
from multiprocessing.sharedctypes import Value
import asyncio
import time
import sys
from urllib.parse import parse_qs, unquote
from swagger import Swagger

_SIG_CACHE = {}


def _sig_params(fn):
    """Parametros de la firma de fn, calculados una sola vez por funcion registrada."""
    try:
        return _SIG_CACHE[fn]
    except (KeyError, TypeError):
        params = list(signature(fn).parameters.values())
        try:
            _SIG_CACHE[fn] = params
        except TypeError:
            pass
        return params


# from swagger_ui_bundle import swagger_ui_path


class Http_status:
    def http_200(self):
        return [b"200", b"OK"]

    def http_201(self):
        return [b"201", b"Created"]

    def http_204(self):
        return [b"204", b"No-Content"]

    def http_304(self):
        return [b"304", b"Not-Modified"]

    def http_400(self):
        return [b"400", b"Bad-Request"]

    def http_401(self):
        return [b"401", b"Unauthorized"]

    def http_403(self):
        return [b"403", b"Forbidden"]

    def http_404(self):
        return [b"404", b"Not-Found"]

    def http_405(self):
        return [b"405", b"Method-Not-Allowed"]

    def http_409(self):
        return [b"409", b"Conflict"]

    def http_410(self):
        return [b"410", b"Gone"]

    def http_413(self):
        return [b"413", b"Content-Too-Large"]

    def http_500(self):
        return [b"500", b"Internal-Server-Error"]

    def http_custom(self, status_code, status_text):
        return b"".join(status_code), b"".join(status_text)


class BaseMiddleware:
    """Clase base extensible para implementar middlewares en APY Framework."""

    def process_request(self, rtype: str, suburl: list, params: list):
        """
        Procesa la peticion antes de llamar al controlador.
        Si retorna una tupla (body, status), interrumpe el ciclo y responde de inmediato.
        """
        return None

    def process_response(self, rtype: str, suburl: list, run, status):
        """Procesa o modifica la respuesta antes de ser enviada al cliente."""
        return run, status


class Router:
    def __init__(self, prefix: str = None):
        self.prefix = prefix
        self.overall_prefix = None
        self.get_methods = {}
        self.get_methods_meta = {}
        self.post_methods = {}
        self.post_methods_meta = {}
        self.put_methods = {}
        self.put_methods_meta = {}
        self.delete_methods = {}
        self.delete_methods_meta = {}
        self.patch_methods = {}
        self.patch_methods_meta = {}
        self.page_urls = {}
        self.api_details = []
        self.dynamic_routes = {
            "GET": [],
            "POST": [],
            "PUT": [],
            "DELETE": [],
            "PATCH": []
        }

    def _register_dynamic(self, method: str, url: str, function, meta):
        if "{" in url and "}" in url:
            import re
            pattern = re.sub(r'\{([a-zA-Z0-9_]+)\}', r'(?P<\1>[^/]+)', url)
            compiled = re.compile(f"^{pattern}$")
            self.dynamic_routes[method].append((compiled, function, meta))

    def match_dynamic_route(self, method: str, path: str):
        routes = self.dynamic_routes.get(method, [])
        for pattern, fn, meta in routes:
            m = pattern.match(path)
            if m:
                return fn, meta, m.groupdict()
        return None

    def get(self, url: str, meta: dict = None):
        def decorator(fn):
            self.add_get(fn, url, meta)
            return fn
        return decorator

    def post(self, url: str, meta: dict = None):
        def decorator(fn):
            self.add_post(fn, url, meta)
            return fn
        return decorator

    def put(self, url: str, meta: dict = None):
        def decorator(fn):
            self.add_put(fn, url, meta)
            return fn
        return decorator

    def delete(self, url: str, meta: dict = None):
        def decorator(fn):
            self.add_delete(fn, url, meta)
            return fn
        return decorator

    def patch(self, url: str, meta: dict = None):
        def decorator(fn):
            self.add_patch(fn, url, meta)
            return fn
        return decorator

    def swagger_generator(self, method_type: str, metadata, url: str, table: str, fields: list = [],):
        if self.prefix:
            url = self.prefix + "/" + url
        swagger_method = {
            "path": "/" + url,
            "method": method_type,
            "summary": "Autogenerated " + method_type + " method",
            "parameters": [],
            "response_model": "",
            "model_fields": [],
            "table": table
        }
        if metadata:
            params = []
            returns = []
            if metadata['recieve']:
                # PARAMETROS DE URL
                for arg in metadata['recieve']:
                    arg_type = ""
                    if arg['type'] is int:
                        arg_type = "int"
                    if arg['type'] is float:
                        arg_type = "float"
                    if arg['type'] is str:
                        arg_type = "string"
                    if arg['type'] is bool:
                        arg_type = "bool"
                    params.append({
                        "name": arg['name'],
                        "in": "query",
                        "required": False,
                        "type": arg_type
                    })

            if metadata['json']:
                params.append({
                    "name": "body",
                    "in": "body",
                    "required": False,
                    "type": "object",
                    "schema": {
                        "type": "object",
                    }
                })
                # MODELO DE ENTRADA
                # for arg in metadata['json']:
                #     pass
                # print(arg)
                # arg_type = ""
                # if arg['type'] is int:
                #     arg_type = "int"
                # if arg['type'] is float:
                #     arg_type = "float"
                # if arg['type'] is str:
                #     arg_type = "string"
                # params.append({
                #     "name": "body",
                #     "in": "body",
                #     "required": True,
                #     "type": "object",
                #     "schema": {
                #         "type": "object",
                #     }
                # })
            if metadata['return']:
                params = []
                for arg in metadata['return']:
                    arg_type = ""
                    # PA DESPUES, ESTO ES EL MODELO DE RESPUESTA
            swagger_method['parameters'] = params
        self.api_details.append(swagger_method)

    def __make_meta(self, function, rtype):
        url_param_types = [int, str, float, bool]
        params = signature(function)
        meta_recieve = []
        meta_json = None
        meta_return = []
        for i in params.parameters:
            if params.parameters[i].annotation in url_param_types:
                meta_recieve.append({
                    "name": params.parameters[i].name,
                    "type": params.parameters[i].annotation
                })
            else:
                meta_json = True
        meta = {
            "recieve": meta_recieve,
            "json": meta_json,
            "return": meta_return
        }
        return meta

    def add_get(self, function, url: str, meta: dict = None):
        table = None
        if meta:
            table = meta['table']
        rel_url = url
        if meta is None:
            meta = self.__make_meta(function, "GET")
        if self.prefix:
            url = self.prefix + "/" + url
        self.get_methods[url] = function
        self._register_dynamic('GET', url, function, meta)
        self._register_dynamic('GET', url, function, meta)
        self.get_methods_meta[url] = meta['recieve']
        self.swagger_generator(method_type="GET", metadata=meta, url=rel_url, table=table)

    def add_post(self, function, url: str, meta: dict = None):
        table = None
        if meta:
            table = meta['table']
        rel_url = url
        if meta is None:
            meta = self.__make_meta(function, "POST")
        if self.prefix:
            url = self.prefix + "/" + url
        self.post_methods[url] = function
        self._register_dynamic('POST', url, function, meta)
        self._register_dynamic('POST', url, function, meta)
        self.post_methods_meta[url] = meta['recieve']
        self.swagger_generator(method_type="POST", metadata=meta, url=rel_url, table=table)

    def add_put(self, function, url: str, meta: dict = None):
        table = None
        if meta:
            table = meta['table']
        rel_url = url
        if meta is None:
            meta = self.__make_meta(function, "PUT")
        if self.prefix:
            url = self.prefix + "/" + url
        self.put_methods[url] = function
        self._register_dynamic('PUT', url, function, meta)
        self._register_dynamic('PUT', url, function, meta)
        self.put_methods_meta[url] = meta['recieve']
        self.swagger_generator(method_type="PUT", metadata=meta, url=rel_url, table=table)

    def add_delete(self, function, url: str, meta: dict = None):
        table = None
        if meta:
            table = meta['table']
        rel_url = url
        if meta is None:
            meta = self.__make_meta(function, "DELETE")
        if self.prefix:
            url = self.prefix + "/" + url
        self.delete_methods[url] = function
        self._register_dynamic('DELETE', url, function, meta)
        self._register_dynamic('DELETE', url, function, meta)
        self.delete_methods_meta[url] = meta['recieve']
        self.swagger_generator(method_type="DELETE", metadata=meta, url=rel_url, table=table)

    def add_patch(self, function, url: str, meta: dict = None):
        table = None
        if meta:
            table = meta['table']
        rel_url = url
        if meta is None:
            meta = self.__make_meta(function, "PATCH")
        if self.prefix:
            url = self.prefix + "/" + url
        self.patch_methods[url] = function
        self._register_dynamic('PATCH', url, function, meta)
        self._register_dynamic('PATCH', url, function, meta)
        self.patch_methods_meta[url] = meta['recieve']
        self.swagger_generator(method_type="PATCH", metadata=meta, url=rel_url, table=table)

    def add_page(self, url, file):
        if self.prefix:
            url = self.prefix + "/" + url
        self.page_urls[url] = file

    def add_router(self, router):
        if router is not None:
            self.get_methods.update(router.get_methods)
            self.get_methods_meta.update(router.get_methods_meta)
            self.post_methods.update(router.post_methods)
            self.post_methods_meta.update(router.post_methods_meta)
            self.put_methods.update(router.put_methods)
            self.put_methods_meta.update(router.put_methods_meta)
            self.delete_methods.update(router.delete_methods)
            self.delete_methods_meta.update(router.delete_methods_meta)
            self.patch_methods.update(router.patch_methods)
            self.patch_methods_meta.update(router.patch_methods_meta)
            self.page_urls.update(router.page_urls)
            for m in self.dynamic_routes:
                self.dynamic_routes[m].extend(router.dynamic_routes.get(m, []))


def _resolve_threads(threads: int = None, ask: bool = False, default: int = 4) -> int:
    """Resuelve la cantidad de hilos a usar evaluando argumento explicito, CLI (--threads/-t),
    variable de entorno APY_THREADS o consulta interactiva si se solicita."""
    if threads is not None:
        try:
            return max(1, int(threads))
        except (ValueError, TypeError):
            pass

    if sys.argv:
        for idx, arg in enumerate(sys.argv):
            if arg in ("--threads", "-t") and idx + 1 < len(sys.argv):
                try:
                    return max(1, int(sys.argv[idx + 1]))
                except ValueError:
                    pass
            elif arg.startswith("--threads="):
                try:
                    return max(1, int(arg.split("=", 1)[1]))
                except ValueError:
                    pass

    env_threads = os.getenv("APY_THREADS")
    if env_threads:
        try:
            return max(1, int(env_threads))
        except ValueError:
            pass

    if ask and sys.stdin and hasattr(sys.stdin, "isatty") and sys.stdin.isatty():
        try:
            print(f"Seleccione el numero de hilos a usar para el servidor [defecto {default}] > ", end="", flush=True)
            ans = input().strip()
            if ans.isdigit() and int(ans) > 0:
                return int(ans)
        except Exception:
            pass

    return default


class Server():
    __DOCS_URL = "docs"
    __METHODS: Router
    __HOST = ""
    __PORT = 0
    __CHUNK_SIZE = 1024
    __SHOW_URLS = False

    sel = selectors.DefaultSelector()
    router = Router()

    status_codes = Http_status()
    error_status = [
        status_codes.http_404(),
        status_codes.http_400()
    ]
    MAX_REQUEST_SIZE = 0.25

    _BASE_CACHE = {}

    @staticmethod
    def safe_static_path(base_dir: str, requested_file: str):
        if not requested_file or "\x00" in requested_file:
            return None
        base_canonical = Server._BASE_CACHE.get(base_dir)
        if base_canonical is None:
            abs_base = base_dir
            if not os.path.isabs(abs_base):
                abs_base = os.path.join(os.path.dirname(os.path.abspath(__file__)), abs_base)
            base_canonical = os.path.realpath(abs_base)
            Server._BASE_CACHE[base_dir] = base_canonical
        # Descarte rapido: si el archivo no existe no hace falta resolver enlaces simbolicos
        if not os.path.isfile(os.path.join(base_canonical, requested_file)):
            return None
        target = os.path.realpath(os.path.join(base_canonical, requested_file))
        try:
            common = os.path.commonpath([base_canonical, target])
            if common == base_canonical and os.path.isfile(target):
                return target
        except Exception:
            return None
        return None

    request_types = ["POST", "GET", "PATCH", "DELETE", "PUT", "OPTIONS", "HEAD"]
    no_ssl = "PGDOH"

    def __init__(self, HOST: str, PORT: int, SHOW_URLS: bool = False, threads: int = None, ask_for_threads: bool = False):
        self.__HOST = HOST
        self.__PORT = PORT
        self.__SHOW_URLS = SHOW_URLS
        self.__THREADS = _resolve_threads(threads=threads, ask=ask_for_threads, default=4)
        self.sel = selectors.DefaultSelector()
        self.executor = ThreadPoolExecutor(max_workers=self.__THREADS) if self.__THREADS > 1 else None
        self.rearm_queue = queue.Queue()
        self.middlewares = []
        print("Initialized server on " + HOST + ":" + str(PORT) + (f" (threads={self.__THREADS})" if self.__THREADS > 1 else ""))

    def set_threads(self, threads: int):
        """Permite reconfigurar dinamicamente el numero de hilos de ejecucion del servidor."""
        new_threads = max(1, int(threads))
        if new_threads == self.__THREADS and self.executor is not None:
            return
        if self.executor is not None:
            try:
                self.executor.shutdown(wait=False)
            except Exception:
                pass
        self.__THREADS = new_threads
        self.executor = ThreadPoolExecutor(max_workers=self.__THREADS) if self.__THREADS > 1 else None
        print(f"Reconfigured server threads to: {self.__THREADS}")

    def check_ask_for_threads(self) -> int:
        """Consulta interactivamente al usuario el numero de hilos deseados."""
        try:
            print(f"Seleccione el numero de hilos para el servidor [actual: {self.__THREADS}] > ", end="", flush=True)
            ans = input().strip()
            if ans.isdigit() and int(ans) > 0:
                chosen = int(ans)
                self.set_threads(chosen)
                return chosen
        except Exception:
            pass
        return self.__THREADS

    def add_middleware(self, middleware: BaseMiddleware):
        self.middlewares.append(middleware)

    _CORS_HEADERS = (b"Access-Control-Allow-Origin: *\r\n"
                     b"Access-Control-Allow-Methods: GET, POST, PUT, DELETE, OPTIONS, PATCH\r\n"
                     b"Access-Control-Allow-Headers: Content-Type, Authorization\r\n"
                     b"Access-Control-Max-Age: 86400\r\n")
    _HEAD_KEEP_ALIVE = b"Connection: keep-alive\r\n"
    _HEAD_CLOSE = b"Connection: close\r\n"
    _KEEP_ALIVE_PARAMS = b"Keep-Alive: timeout=5, max=1000\r\n"

    # SE ENCARGA DE ENVIAR LA RESPUESTA AL CLIENTE
    def sender(self, s: socket, body: str, status: [], keep_alive: bool = False):
        try:
            raw_bytes = json_dumps_bytes(body)
            response = b''.join((
                b'HTTP/1.1 ', status[0], b' ', status[1], b'\r\n'
                b'Content-Type: application/json; charset=UTF-8\r\n'
                b'Content-Length: ', str(len(raw_bytes)).encode('ascii'), b'\r\n',
                self._HEAD_KEEP_ALIVE if keep_alive else self._HEAD_CLOSE,
                self._CORS_HEADERS,
                self._KEEP_ALIVE_PARAMS if keep_alive else b'',
                b'\r\n',
                raw_bytes))
            s.sendall(response)
        except Exception as err:
            print("SENDER ERROR:", err)

    def sender_options(self, s: socket, status: []):
        try:
            headers = {
                'Content-Type': 'application/json; charset=UTF-8',
                'Content-Length': '0',
                'Connection': 'close',
                "Access-Control-Allow-Origin": "*",
                "Access-Control-Allow-Methods": "GET, POST, PUT, DELETE, OPTIONS, PATCH",
                "Access-Control-Allow-Headers": "Content-Type, Authorization",
                "Access-Control-Max-Age": "86400"
            }
            headers_raw = '\r\n'.join('%s: %s' % (k, v) for k, v in headers.items()) + '\r\n\r\n'
            response_proto = b'HTTP/1.1'
            response_status = status[0]
            response_status_text = status[1]
            s.send(b'%s %s %s\r\n' % (response_proto, response_status, response_status_text))
            s.send(bytes(headers_raw, 'utf-8'))
        except Exception as err:
            print("SENDER OPTIONS ERROR:", err)

    def senderHtml(self, s: socket, body, status: []):
        try:
            response_proto = b'HTTP/1.1'
            response_status = status[0]
            response_status_text = status[1]
            s.send(b'%s %s %s\r\n\r\n' % (response_proto, response_status, response_status_text))
            if isinstance(body, bytes):
                s.send(body)
            else:
                s.send(bytes(str(body), 'utf-8'))
        except Exception as err:
            print("SENDER HTML ERROR:", err)

    # ACCEPTA LAS CONEXIONES A LOS SOCKETS
    def accept_wrapper(self, sock):
        try:
            conn, addr = sock.accept()
            conn.setblocking(True)
            try:
                conn.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            except OSError:
                pass
            data = types.SimpleNamespace(addr=addr, inb=b"", outb=b"")
            events = selectors.EVENT_READ
            self.sel.register(conn, events, data=data)
        except Exception as err:
            print(err)

    # SE ENCARGA DE RECIBIR LAS PETICIONES Y ENRUTARLAS AL CONSTRUCTOR DE PETICIONES
    # Y POSTERIORMENTE AL MANEJADOR PARA SER LLAMADAS

    def get_msg_len(self, recv_data):
        try:
            sp = recv_data.find(b' ', 0, 8)
            if sp <= 0 or recv_data[:sp].decode('ascii', 'ignore') not in self.request_types:
                return None
            lowered = recv_data.lower()
            start = lowered.find(b'content-length:')
            if start < 0:
                return None
            start += 15
            end = lowered.find(b'\r', start)
            return (lowered[start:end] if end >= 0 else lowered[start:]).strip().decode('ascii')
        except Exception as err:
            print(err)
            return None

    def get_connection(self, key, mask):
        try:
            sock = key.fileobj
            data = key.data
            data_dict = vars(data)
            if mask & selectors.EVENT_READ:  # INICIALIZA LA VARIABLE QUE ALMACENA EL MENSAJE RECIBIDO
                chunks = []  # LISTA QUE ALMACENA LOS TROZOS DEl BODY
                bytes_recd = 0  # CONTADOR DE LOS BYTES RECIBIDOS
                msg_len = 0
                chunk = sock.recv(1024)
                if not chunk:
                    try:
                        self.sel.unregister(sock)
                        sock.close()
                    except Exception:
                        pass
                    return
                chunks.append(chunk)
                msg_len = self.get_msg_len(chunk)
                if msg_len is not None:
                    msg_len = int(msg_len)
                    if len(chunk) == 1024:
                        while bytes_recd < msg_len:
                            chunk = sock.recv(
                                min(msg_len - bytes_recd, self.__CHUNK_SIZE))  # LEE UN TROZO DE 2048 BYTES DEL MENSAJE
                            if not chunk:
                                raise RuntimeError("ERROR")
                            chunks.append(chunk)  # GUARDA EL TROZO EN LA LISTA CHUNKS
                            bytes_recd += len(chunk)  # SUMA LOS BYTES RECIBIDOS
                            if len(chunk) < self.__CHUNK_SIZE and msg_len - bytes_recd < self.__CHUNK_SIZE:
                                break
                recv_data = b"".join(chunks)  # SUMA TODOS LOS TROZOS EN UNA CADENA DE BYTES
                if msg_len is not None:
                    if int(msg_len) > (self.MAX_REQUEST_SIZE * pow(1024, 2)):
                        body = {"Message": "Content Too Large",
                                "Content-Lenght": msg_len,
                                "Max-Content-Lenght": (self.MAX_REQUEST_SIZE * pow(1024, 2))
                                }
                        self.sender(sock, body, self.status_codes.http_413())
                        self.sel.unregister(sock)
                        sock.close()
                        return
                # A PARTIR DE AQUI SI JALA
                str_recv_data = str(recv_data, 'UTF8')
                raw = str_recv_data.split("\r\n\r\n", 1)
                if (str_recv_data != ''):
                    # Deteccion de soporte Keep-Alive (solo en las cabeceras)
                    keep_alive = False
                    lower_data = raw[0].lower()
                    if "connection: keep-alive" in lower_data:
                        keep_alive = True
                    elif "connection: close" in lower_data:
                        keep_alive = False
                    else:
                        keep_alive = "http/1.1" in lower_data

                    rtype, params = self.request_constructor(data_dict['addr'][1], raw)
                    if params != None:
                        if self.executor is not None:
                            try:
                                self.sel.unregister(sock)
                            except Exception:
                                pass
                            self.executor.submit(self._worker_handle_request, sock, rtype, params, keep_alive, data_dict)
                            return
                        else:
                            self._worker_handle_request_sync(sock, rtype, params, keep_alive, data_dict)
                            return
                else:
                    try:
                        self.sel.unregister(sock)
                        sock.close()
                    except Exception:
                        pass
                    return
                if recv_data:
                    data.outb += recv_data
        except Exception as err:
            try:
                self.sel.unregister(sock)
                sock.close()
            except Exception:
                pass
            print("CONNECTION ERROR:"+ str(err))

    def _worker_handle_request(self, sock, rtype, params, keep_alive, data_dict):
        try:
            suburl = self.get_url(params)
            safe_file = None if self._is_api_route(suburl[0]) else self.safe_static_path("htdocs", suburl[0])
            if suburl[0] not in self.__METHODS.page_urls and not safe_file:
                run, status = self.handle_request(rtype, suburl, params)
                if run == "OPTIONS":
                    if self.__SHOW_URLS:
                        print(rtype, "REQUEST ACCEPED FROM", data_dict['addr'], "- STATUS:",
                              status[0].decode("utf-8"), status[1].decode("utf-8"))
                    self.sender_options(sock, status)
                if status not in self.error_status:
                    if self.__SHOW_URLS:
                        print(rtype, "REQUEST ACCEPED FROM", data_dict['addr'], "- STATUS:",
                              status[0].decode("utf-8"), status[1].decode("utf-8"))
                    self.sender(sock, run, status, keep_alive=keep_alive)
                else:
                    if self.__SHOW_URLS:
                        print(rtype, "REQUEST FAILED FROM", data_dict['addr'], "- STATUS",
                              status[0].decode("utf-8"), "ERROR -", run)
                    self.sender(sock, run, status, keep_alive=keep_alive)
            else:
                url = suburl[0]
                if safe_file:
                    is_binary = safe_file.endswith((".ico", ".png", ".jpg", ".jpeg"))
                    mode = "rb" if is_binary else "r"
                    encoding = None if is_binary else "utf-8"
                    with open(safe_file, mode, encoding=encoding, errors=None if is_binary else "replace") as f:
                        content = f.read()
                    self.senderHtml(sock, content, self.status_codes.http_200())
                elif url in self.router.page_urls:
                    page_safe = self.safe_static_path("htdocs", self.router.page_urls[url])
                    if page_safe:
                        is_binary = page_safe.endswith((".ico", ".png", ".jpg", ".jpeg"))
                        mode = "rb" if is_binary else "r"
                        encoding = None if is_binary else "utf-8"
                        with open(page_safe, mode, encoding=encoding, errors=None if is_binary else "replace") as file:
                            content = file.read()
                        self.senderHtml(sock, content, self.status_codes.http_200())
                    else:
                        self.senderHtml(sock, '', self.status_codes.http_404())
                else:
                    self.senderHtml(sock, '', self.status_codes.http_404())
            if keep_alive:
                self.rearm_queue.put((sock, data_dict))
            else:
                try:
                    sock.close()
                except Exception:
                    pass
        except Exception:
            try:
                sock.close()
            except Exception:
                pass

    def _worker_handle_request_sync(self, sock, rtype, params, keep_alive, data_dict):
        try:
            suburl = self.get_url(params)
            safe_file = None if self._is_api_route(suburl[0]) else self.safe_static_path("htdocs", suburl[0])
            if suburl[0] not in self.__METHODS.page_urls and not safe_file:
                run, status = self.handle_request(rtype, suburl, params)
                if run == "OPTIONS":
                    if self.__SHOW_URLS:
                        print(rtype, "REQUEST ACCEPED FROM", data_dict['addr'], "- STATUS:",
                              status[0].decode("utf-8"), status[1].decode("utf-8"))
                    self.sender_options(sock, status)
                if status not in self.error_status:
                    if self.__SHOW_URLS:
                        print(rtype, "REQUEST ACCEPED FROM", data_dict['addr'], "- STATUS:",
                              status[0].decode("utf-8"), status[1].decode("utf-8"))
                    self.sender(sock, run, status, keep_alive=keep_alive)
                else:
                    if self.__SHOW_URLS:
                        print(rtype, "REQUEST FAILED FROM", data_dict['addr'], "- STATUS",
                              status[0].decode("utf-8"), "ERROR -", run)
                    self.sender(sock, run, status, keep_alive=keep_alive)
            else:
                url = suburl[0]
                if safe_file:
                    is_binary = safe_file.endswith((".ico", ".png", ".jpg", ".jpeg"))
                    mode = "rb" if is_binary else "r"
                    encoding = None if is_binary else "utf-8"
                    with open(safe_file, mode, encoding=encoding, errors=None if is_binary else "replace") as f:
                        content = f.read()
                    self.senderHtml(sock, content, self.status_codes.http_200())
                elif url in self.router.page_urls:
                    page_safe = self.safe_static_path("htdocs", self.router.page_urls[url])
                    if page_safe:
                        is_binary = page_safe.endswith((".ico", ".png", ".jpg", ".jpeg"))
                        mode = "rb" if is_binary else "r"
                        encoding = None if is_binary else "utf-8"
                        with open(page_safe, mode, encoding=encoding, errors=None if is_binary else "replace") as file:
                            content = file.read()
                        self.senderHtml(sock, content, self.status_codes.http_200())
                    else:
                        self.senderHtml(sock, '', self.status_codes.http_404())
                else:
                    self.senderHtml(sock, '', self.status_codes.http_404())
            if not keep_alive:
                try:
                    self.sel.unregister(sock)
                    sock.close()
                except Exception:
                    pass
        except Exception:
            try:
                self.sel.unregister(sock)
                sock.close()
            except Exception:
                pass

    def handle_request_html(self, suburl):
        try:
            return self.__METHODS.page_urls[suburl], self.status_codes.http_201()
        except Exception as err:
            print(err)

    # MANEJA LA LLAMADA A EL METODO ESPECIFICADO EN LA URL Y SU ESTATUS
    def _is_api_route(self, path):
        m = self.__METHODS
        return (path in m.get_methods or path in m.post_methods or path in m.put_methods
                or path in m.delete_methods or path in m.patch_methods)

    def handle_request(self, rtype, suburl, params):
        run = None
        status = None
        if params[0][:7] == "OPTIONS":
            rtype = "OPTIONS"
        for mw in self.middlewares:
            early = mw.process_request(rtype, suburl, params)
            if early is not None:
                return early[0], early[1]
        try:
            if suburl[0] == self.__DOCS_URL:
                return open(suburl[0]).read(), self.status_codes.http_201(), 0
            if not self._is_api_route(suburl[0]) and os.path.isfile("htdocs/" + suburl[0]):
                return open("htdocs/" + suburl[0]).read(), self.status_codes.http_201(), 0
            # AGREGAR CAPACIDAD PARA INCLUIR CUALQUIER HTML
            if len(suburl[0]) > 1:
                if rtype == "GET":
                    handler = None
                    meta = None
                    path_params = {}
                    if suburl[0] in self.__METHODS.get_methods:
                        handler = self.__METHODS.get_methods[suburl[0]]
                        meta = self.__METHODS.get_methods_meta.get(suburl[0], [])
                    else:
                        matched = self.__METHODS.match_dynamic_route("GET", suburl[0])
                        if matched:
                            handler, meta, path_params = matched
                    if handler is None:
                        return "Not found", self.status_codes.http_404()

                    args = self.url_paramters(params=suburl[1], function=handler, meta=meta or [])
                    if args is None:
                        args = {}
                    args.update(path_params)
                    if not args:
                        run, status = handler()
                    else:
                        run, status = handler(**args)
                    if run == None:
                        return "Not found", self.status_codes.http_404()
                    for mw in reversed(self.middlewares):
                        run, status = mw.process_response(rtype, suburl, run, status)
                    return run, status
                if rtype == "POST":
                    raw_body = params[1].strip() if len(params) > 1 and params[1] else ""
                    try:
                        request = json_loads(raw_body) if raw_body else {}
                    except Exception:
                        request = raw_body
                    if suburl[0] not in self.__METHODS.post_methods:
                        return "'" + suburl[0] + "' Not found", self.status_codes.http_404()
                    fn = self.__METHODS.post_methods[suburl[0]]
                    try:
                        sig_params = _sig_params(fn)
                        if len(sig_params) == 0:
                            run, status = fn()
                        else:
                            run, status = fn(request)
                    except Exception:
                        run, status = fn(request)
                    return run, status
                if rtype == "PUT":
                    if suburl[0] not in self.__METHODS.put_methods:
                        return "'" + suburl[0] + "' Not found", self.status_codes.http_404()
                    raw_body = params[1].strip() if len(params) > 1 and params[1] else ""
                    try:
                        request = json_loads(raw_body) if raw_body else {}
                    except Exception:
                        request = raw_body
                    fn = self.__METHODS.put_methods[suburl[0]]
                    meta = self.__METHODS.put_methods_meta.get(suburl[0], [])
                    args = self.url_paramters(params=suburl[1],
                                              function=fn,
                                              request=raw_body,
                                              meta=meta) or {}
                    try:
                        sig_params = _sig_params(fn)
                        if len(sig_params) == 0:
                            run, status = fn()
                        elif len(sig_params) == 1 and not args:
                            run, status = fn(request)
                        else:
                            first_name = sig_params[0].name
                            if first_name not in args and (first_name in ('request', 'payload', 'data', 'body') or len(sig_params) > len(args)):
                                run, status = fn(request, **args)
                            else:
                                run, status = fn(**args)
                    except Exception:
                        run, status = fn(request, **args)
                    if run == None:
                        return "Not found", self.status_codes.http_404()
                    return run, status
                if rtype == "DELETE":
                    params = self.url_paramters(params=suburl[1],
                                                function=self.__METHODS.delete_methods[suburl[0]],
                                                meta=self.__METHODS.delete_methods_meta[suburl[0]])
                    run, status = self.__METHODS.delete_methods[suburl[0]](**params)
                    if run == None:
                        return "Not found", self.status_codes.http_404()
                    return run, status
                if rtype == "HEAD":
                    pass

                if rtype == "OPTIONS":
                    run = "OPTIONS"
                    status = self.status_codes.http_200()
                    return run, status
                if rtype == "PATCH":
                    if suburl[0] not in self.__METHODS.patch_methods:
                        return "'" + suburl[0] + "' Not found", self.status_codes.http_404()
                    raw_body = params[1].strip() if len(params) > 1 and params[1] else ""
                    try:
                        request = json_loads(raw_body) if raw_body else {}
                    except Exception:
                        request = raw_body
                    fn = self.__METHODS.patch_methods[suburl[0]]
                    meta = self.__METHODS.patch_methods_meta.get(suburl[0], [])
                    args = self.url_paramters(params=suburl[1],
                                              function=fn,
                                              request=raw_body,
                                              meta=meta) or {}
                    try:
                        sig_params = _sig_params(fn)
                        if len(sig_params) == 0:
                            run, status = fn()
                        elif len(sig_params) == 1 and not args:
                            run, status = fn(request)
                        else:
                            first_name = sig_params[0].name
                            if first_name not in args and (first_name in ('request', 'payload', 'data', 'body') or len(sig_params) > len(args)):
                                run, status = fn(request, **args)
                            else:
                                run, status = fn(**args)
                    except Exception:
                        run, status = fn(request, **args)
                    if run == None:
                        return "Not found", self.status_codes.http_404()
                    return run, status
            else:
                return 'not allowed', self.status_codes.http_404(), 1
        except Exception as err:
            print("ERROR " + str(err))
            return err, self.status_codes.http_400()

    _META_KINDS = {}

    @classmethod
    def _meta_plan(cls, meta):
        """Convierte meta en [(nombre, tipo)] una sola vez por lista de metadatos registrada."""
        cached = cls._META_KINDS.get(id(meta))
        if cached is not None and cached[0] is meta:
            return cached[1]
        plan = []
        for arg in meta:
            arg_type = str(arg['type'])
            if 'int' in arg_type:
                kind = 'int'
            elif 'float' in arg_type:
                kind = 'float'
            elif 'bool' in arg_type:
                kind = 'bool'
            elif 'str' in arg_type:
                kind = 'str'
            else:
                kind = 'other'
            plan.append((str(arg['name']), kind))
        if len(cls._META_KINDS) < 4096:
            cls._META_KINDS[id(meta)] = (meta, plan)
        return plan

    def url_paramters(self, params: str, function, meta, request: str = ""):
        try:
            parsed_query = parse_qs(params, keep_blank_values=True) if params else {}
            data = {}
            for arg_name, kind in self._meta_plan(meta):
                if arg_name in parsed_query:
                    raw_val = parsed_query[arg_name][0]
                    if kind == 'int':
                        data[arg_name] = int(raw_val)
                    elif kind == 'float':
                        data[arg_name] = float(raw_val)
                    elif kind == 'bool':
                        data[arg_name] = raw_val.lower() in ('true', '1', 'yes', 't')
                    elif kind == 'str':
                        data[arg_name] = unquote(raw_val).replace("'", "")
                    else:
                        data[arg_name] = self.guess_type(raw_val)
                else:
                    if request and request != "":
                        try:
                            data[arg_name] = json_loads(request)
                        except Exception:
                            data[arg_name] = None
                    else:
                        data[arg_name] = None
            return data
        except Exception as err:
            return None

    # SE ENCARGA DE TOMAR LA URL DEL METODO QUE DEBE SER LLAMADO
    def get_url(self, params):
        try:
            if not params or not params[0]:
                return ["", ""]
            lines = params[0].split("\n")
            if not lines or not lines[0]:
                return ["", ""]
            url_parts = lines[0].strip().split(" ")
            if len(url_parts) < 2:
                return ["", ""]
            suburl = url_parts[1].lstrip("/")
            if "?" not in suburl:
                suburl = [suburl, ""]
            else:
                suburl = suburl.split("?", 1)
            return suburl
        except Exception as err:
            return ["", ""]

    # SE ENCARGA DE ENSAMBLAR LAS PETICIONES QUE CONSTAN DE MAS DE UN MENSAJE,
    # LAS DE UN SOLO MENSAJE LAS PASA COMO LISTA

    def request_constructor(self, port: str, raw: list):
        try:
            head = raw[0]
            method = head[:head.find(" ")] if " " in head[:8] else head[:7]
            body = raw[1] if len(raw) > 1 else ""
            if method in ("POST", "PATCH", "PUT"):
                return method, [head, body]
            if method in ("GET", "DELETE", "HEAD", "OPTIONS"):
                return method, [head]
        except Exception as err:
            print(err)

    def guess_type(self, var):
        try:
            var = str(var)
            try:
                var = int(var)
                return var
            except ValueError:
                pass
            try:
                var = float(var)
                return var
            except ValueError:
                pass
            try:
                if var == 'True':
                    return True
                if var == 'False':
                    return False
            except ValueError:
                pass
            return var
        except Exception as err:
            print(err)

    # MANEJADOR DE LAS PETICIONES
    def run(self, threads: int = None, ask_for_threads: bool = False, engine: str = "selector"):
        if engine not in ("selector", "async-http"):
            raise ValueError(f"Unknown HTTP engine: {engine}")
        if engine == "async-http":
            from server_async import run_async_http
        try:
            if threads is not None:
                self.set_threads(threads)
            elif ask_for_threads:
                self.check_ask_for_threads()
            elif any(arg in ("--ask-threads", "--interactive-threads") for arg in sys.argv):
                self.check_ask_for_threads()
            elif any(arg in ("--threads", "-t") or arg.startswith("--threads=") for arg in sys.argv):
                cli_threads = _resolve_threads(threads=None, ask=False, default=self.__THREADS)
                if cli_threads != self.__THREADS:
                    self.set_threads(cli_threads)

            print(f"Starting APY Server on {self.__HOST}:{self.__PORT} with {self.__THREADS} worker thread(s)...")
            self.__METHODS = self.router
            self.__METHODS.add_page(url="swagger", file="swagger.html")
            self.__METHODS.add_page(url="swagger_json", file="swagger.json")
            self.__METHODS.add_page(url="favicon.ico", file="favicon.png")
            swagger = Swagger()
            swagger_json = swagger.generate_swagger(api_details=self.__METHODS.api_details,
                                                    host=self.__HOST,
                                                    port=self.__PORT)
            swagger_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'htdocs', 'swagger.json')
            os.makedirs(os.path.dirname(swagger_path), exist_ok=True)
            with open(swagger_path, 'w') as f:
                f.write(swagger_json)
            if self.__SHOW_URLS:
                for g in self.__METHODS.get_methods.keys():
                    print("http://" + self.__HOST + ":" + str(self.__PORT) + "/" + g)
                for g in self.__METHODS.post_methods.keys():
                    print("http://" + self.__HOST + ":" + str(self.__PORT) + "/" + g)
                for g in self.__METHODS.put_methods.keys():
                    print("http://" + self.__HOST + ":" + str(self.__PORT) + "/" + g)
                for g in self.__METHODS.delete_methods.keys():
                    print("http://" + self.__HOST + ":" + str(self.__PORT) + "/" + g)
                for g in self.__METHODS.patch_methods.keys():
                    print("http://" + self.__HOST + ":" + str(self.__PORT) + "/" + g)
                total = (len(self.__METHODS.get_methods) + len(self.__METHODS.post_methods)
                         + len(self.__METHODS.put_methods) + len(self.__METHODS.delete_methods)
                         + len(self.__METHODS.patch_methods))
                print(str(total)+" GENERATED METHODS")
            if engine == "async-http":
                run_async_http(self, self.__HOST, self.__PORT)
                return
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                if sys.platform != 'win32':
                    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                s.bind((self.__HOST, self.__PORT))
                s.listen()
                s.setblocking(False)
                self.sel.register(s, selectors.EVENT_READ, data=None)
                while True:
                    if self.executor is not None:
                        while not self.rearm_queue.empty():
                            try:
                                rearm_sock, rearm_data = self.rearm_queue.get_nowait()
                                data = types.SimpleNamespace(addr=rearm_data['addr'], inb=b"", outb=b"")
                                self.sel.register(rearm_sock, selectors.EVENT_READ, data=data)
                            except Exception:
                                try:
                                    rearm_sock.close()
                                except Exception:
                                    pass
                    events = self.sel.select(timeout=0.005 if self.executor is not None else None)
                    for key, mask in events:
                        if key.data is None:
                            self.accept_wrapper(key.fileobj)
                        else:
                            self.get_connection(key, mask)
        except Exception as err:
            print(err)
            if engine == "async-http":
                raise


# CLASE QUE ALMACENA TODOS LOS METODOS DE LA API, LOS CUALES POSTERIORMENTE SE DAN AL SERVIDOR EN SU CONSTRUCTOR

class Request:
    pass


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="MicroFrameworkAPY Server")
    parser.add_argument("--host", default=os.getenv("APY_HOST", "127.0.0.1"), help="Host address (default: 127.0.0.1)")
    parser.add_argument("--port", "-p", type=int, default=int(os.getenv("APY_PORT", "4201")), help="Port (default: 4201)")
    parser.add_argument("--threads", "-t", type=int, default=None, help="Worker threads (default: 4)")
    parser.add_argument("--ask-threads", action="store_true", help="Ask interactively for number of threads")
    args, _ = parser.parse_known_args()
    server_instance = Server(HOST=args.host, PORT=args.port, threads=args.threads, ask_for_threads=args.ask_threads)
    server_instance.run()
