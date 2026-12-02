import unittest
import sys
import os
import asyncio
import importlib.util
import json
import threading
from unittest.mock import mock_open, patch

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "venv", "Lib", "site-packages")))

from server import Server, Http_status, Router


class TestServerProtocol(unittest.TestCase):
    """Pruebas para el manejo de protocolo HTTP, parseo y codigos de estado."""

    def setUp(self):
        self.server = Server(HOST="127.0.0.1", PORT=9999)
        self.status = Http_status()

    def test_http_status_codes(self):
        """Verifica la respuesta de codigos HTTP basicos."""
        self.assertEqual(self.status.http_200(), [b"200", b"OK"])
        self.assertEqual(self.status.http_201(), [b"201", b"Created"])
        self.assertEqual(self.status.http_404(), [b"404", b"Not-Found"])
        self.assertEqual(self.status.http_400(), [b"400", b"Bad-Request"])

    def test_get_url_standard(self):
        """Verifica la extraccion de ruta y query string en peticiones bien formadas."""
        raw_request = ["GET /api/v1/usuarios?rol=admin&activo=true HTTP/1.1\r\nHost: localhost\r\n\r\n"]
        suburl = self.server.get_url(raw_request)
        self.assertEqual(suburl[0], "api/v1/usuarios")
        self.assertEqual(suburl[1], "rol=admin&activo=true")

    def test_get_url_without_query_params(self):
        """Verifica la extraccion de ruta sin query params."""
        raw_request = ["GET /api/v1/saludo HTTP/1.1\r\nHost: localhost\r\n\r\n"]
        suburl = self.server.get_url(raw_request)
        self.assertEqual(suburl[0], "api/v1/saludo")
        self.assertEqual(suburl[1], "")

    def test_request_constructor_methods(self):
        """Verifica que el constructor de peticion identifique el metodo HTTP correcto."""
        post_raw = ["POST /api/v1/crear HTTP/1.1\r\n", '{"nombre": "test"}']
        rtype, data = self.server.request_constructor(8080, post_raw)
        self.assertEqual(rtype, "POST")
        self.assertEqual(data[1], '{"nombre": "test"}')

        get_raw = ["GET /api/v1/items HTTP/1.1\r\nHost: localhost"]
        rtype, data = self.server.request_constructor(8080, get_raw)
        self.assertEqual(rtype, "GET")

    def test_malformed_request_resilience(self):
        """
        Verifica que una peticion malformada o vacia no cause una excepcion no controlada.
        """
        empty_raw = [""]
        try:
            suburl = self.server.get_url(empty_raw)
            # Debe retornar cadena vacia o lista segura sin lanzar excepcion no capturada
            self.assertTrue(isinstance(suburl, (list, str)))
        except Exception as e:
            self.fail(f"get_url fallo con excepcion no controlada ante request vacia: {e}")

    def test_guess_type(self):
        """Verifica la deduccion automatica de tipos escalares."""
        self.assertEqual(self.server.guess_type("123"), 123)
        self.assertEqual(self.server.guess_type("45.67"), 45.67)
        self.assertEqual(self.server.guess_type("True"), True)
        self.assertEqual(self.server.guess_type("False"), False)
        self.assertEqual(self.server.guess_type("texto_plano"), "texto_plano")

    def test_sender_cors_and_crlf_formatting(self):
        """Verifica que sender formatee cabeceras con CRLF y CORS conforme al estandar."""
        class MockSocket:
            def __init__(self):
                self.buffer = b""
            def sendall(self, data):
                self.buffer += data
            def send(self, data):
                self.buffer += data

        sock = MockSocket()
        self.server.sender(sock, {"mensaje": "hola"}, self.status.http_200())

        # Debe contener terminadores CRLF
        self.assertIn(b"HTTP/1.1 200 OK\r\n", sock.buffer)
        self.assertIn(b"Content-Type: application/json; charset=UTF-8\r\n", sock.buffer)
        self.assertIn(b"Access-Control-Allow-Origin: *\r\n", sock.buffer)
        # No debe contener Access-Control-Allow-Credentials cuando el origen es comodin
        self.assertNotIn(b"Access-Control-Allow-Credentials", sock.buffer)
        # Debe contener doble CRLF antes del body
        self.assertIn(b"\r\n\r\n", sock.buffer)

    def test_sender_keep_alive_headers(self):
        """Verifica que el modo keep-alive agregue cabeceras Connection y Keep-Alive correspondientes."""
        class MockSocket:
            def __init__(self):
                self.buffer = b""
            def sendall(self, data):
                self.buffer += data
            def send(self, data):
                self.buffer += data

        sock = MockSocket()
        self.server.sender(sock, {"status": "ok"}, self.status.http_200(), keep_alive=True)

        self.assertIn(b"Connection: keep-alive\r\n", sock.buffer)
        self.assertIn(b"Keep-Alive: timeout=5, max=1000\r\n", sock.buffer)

    def test_url_parameters_named_mapping_arbitrary_order(self):
        """Verifica que url_paramters asigne parametros por nombre sin importar el orden en la query."""
        meta = [
            {"name": "id", "type": int},
            {"name": "nombre", "type": str},
            {"name": "activo", "type": bool}
        ]
        query_string = "activo=true&id=42&nombre=Carlos%20Ayala"
        result = self.server.url_paramters(params=query_string, function=None, meta=meta)

        self.assertIsNotNone(result)
        self.assertEqual(result["id"], 42)
        self.assertEqual(result["nombre"], "Carlos Ayala")
        self.assertEqual(result["activo"], True)

    def test_fast_json_roundtrip(self):
        """Verifica la serializacion y deserializacion rapida de JSON."""
        from server import json_dumps, json_loads
        data = {"clave": "valor", "numero": 123, "lista": [1, 2, 3]}
        encoded = json_dumps(data)
        decoded = json_loads(encoded)
        self.assertEqual(data, decoded)

    def test_server_threads_configuration(self):
        """Verifica que Server configure correctamente el pool de hilos y modo monohilo."""
        s4 = Server(HOST="127.0.0.1", PORT=9996, threads=4)
        self.assertIsNotNone(s4.executor)
        self.assertEqual(s4.executor._max_workers, 4)

        # Reconfiguracion dinamica de hilos
        s4.set_threads(8)
        self.assertEqual(s4.executor._max_workers, 8)

        s1 = Server(HOST="127.0.0.1", PORT=9995, threads=1)
        self.assertIsNone(s1.executor)

    @unittest.skipUnless(importlib.util.find_spec("httptools"), "httptools is not installed")
    def test_async_engine_selection_and_invalid_engine(self):
        self.server.router = Router()
        with patch("server_async.run_async_http") as run_async, \
                patch("server.Swagger") as swagger, \
                patch("server.os.makedirs"), patch("builtins.open", mock_open()):
            swagger.return_value.generate_swagger.return_value = "{}"
            self.server.run(engine="async-http")
            run_async.assert_called_once_with(self.server, "127.0.0.1", 9999)
        with self.assertRaises(ValueError):
            self.server.run(engine="unknown")

    @unittest.skipUnless(importlib.util.find_spec("uvloop") and importlib.util.find_spec("httptools"),
                         "uvloop and httptools are required")
    def test_async_engine_runs_uvloop(self):
        import uvloop
        from server_async import run_async_http

        observed = []
        async def serve(server, host, port):
            observed.append(asyncio.get_running_loop())

        with patch("server_async._serve", serve):
            run_async_http(self.server, "127.0.0.1", 0)
        self.assertIsInstance(observed[0], uvloop.Loop)


@unittest.skipUnless(importlib.util.find_spec("httptools"), "httptools is not installed")
class TestAsyncHttpProtocol(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        from server_async import HttpProtocol
        self.server = Server(HOST="127.0.0.1", PORT=0, threads=1)
        self.server.router = Router()
        self.server._Server__METHODS = self.server.router
        self.server.router.add_get(lambda value="default": ({"value": value}, [b"200", b"OK"]), "echo/get")
        self.server.router.add_post(lambda payload: (payload, [b"200", b"OK"]), "echo/post")
        loop = asyncio.get_running_loop()
        self.listener = await loop.create_server(lambda: HttpProtocol(self.server), "127.0.0.1", 0)
        self.port = self.listener.sockets[0].getsockname()[1]

    async def asyncTearDown(self):
        self.listener.close()
        await self.listener.wait_closed()
        self.server.sel.close()

    async def read_response(self, reader):
        headers = await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), 2)
        lines = headers.split(b"\r\n")
        length = next(int(line.split(b":", 1)[1]) for line in lines if line.lower().startswith(b"content-length:"))
        body = await asyncio.wait_for(reader.readexactly(length), 2)
        return lines[0], body

    async def test_fragmented_body_and_pipelined_requests(self):
        reader, writer = await asyncio.open_connection("127.0.0.1", self.port)
        writer.write(b"POST /echo/post HTTP/1.1\r\nHost: localhost\r\nContent-Length: 13\r\n\r\n")
        await writer.drain()
        writer.write(b'{"value": 42}')
        writer.write(b"GET /echo/get HTTP/1.1\r\nHost: localhost\r\nConnection: close\r\n\r\n")
        await writer.drain()
        first = await self.read_response(reader)
        second = await self.read_response(reader)
        self.assertEqual(first[0], b"HTTP/1.1 200 OK")
        self.assertEqual(json.loads(first[1]), {"value": 42})
        self.assertEqual(second[0], b"HTTP/1.1 200 OK")
        self.assertEqual(json.loads(second[1]), {"value": "default"})
        self.assertEqual(await reader.read(), b"")
        writer.close()
        await writer.wait_closed()

    async def test_oversized_body_returns_413(self):
        self.server.MAX_REQUEST_SIZE = 0.00001
        reader, writer = await asyncio.open_connection("127.0.0.1", self.port)
        writer.write(b"POST /echo/post HTTP/1.1\r\nHost: localhost\r\nContent-Length: 20\r\n\r\n")
        await writer.drain()
        status, _ = await self.read_response(reader)
        self.assertEqual(status, b"HTTP/1.1 413 Content Too Large")
        self.assertEqual(await reader.read(), b"")
        writer.close()
        await writer.wait_closed()

    async def test_expect_continue_and_rejected_expectation(self):
        reader, writer = await asyncio.open_connection("127.0.0.1", self.port)
        writer.write(
            b"POST /echo/post HTTP/1.1\r\nHost: localhost\r\n"
            b"Expect: 100-continue\r\nContent-Length: 7\r\nConnection: close\r\n\r\n"
        )
        await writer.drain()
        self.assertEqual(await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), 2),
                         b"HTTP/1.1 100 Continue\r\n\r\n")
        writer.write(b'{"a":1}')
        await writer.drain()
        status, body = await self.read_response(reader)
        self.assertEqual(status, b"HTTP/1.1 200 OK")
        self.assertEqual(json.loads(body), {"a": 1})
        writer.close()
        await writer.wait_closed()

        reader, writer = await asyncio.open_connection("127.0.0.1", self.port)
        writer.write(b"POST /echo/post HTTP/1.1\r\nHost: localhost\r\nExpect: other\r\nContent-Length: 7\r\n\r\n")
        await writer.drain()
        status, _ = await self.read_response(reader)
        self.assertEqual(status, b"HTTP/1.1 417 Expectation Failed")
        writer.close()
        await writer.wait_closed()

    async def test_threaded_handlers_run_off_event_loop(self):
        self.server.set_threads(2)
        main_thread = threading.get_ident()
        self.server.router.add_get(lambda: ({"thread": threading.get_ident()}, [b"200", b"OK"]), "thread")
        reader, writer = await asyncio.open_connection("127.0.0.1", self.port)
        writer.write(b"GET /thread HTTP/1.1\r\nHost: localhost\r\nConnection: close\r\n\r\n")
        await writer.drain()
        status, body = await self.read_response(reader)
        self.assertEqual(status, b"HTTP/1.1 200 OK")
        self.assertNotEqual(json.loads(body)["thread"], main_thread)
        writer.close()
        await writer.wait_closed()
        self.server.executor.shutdown(wait=True)

    async def test_chunked_body_and_malformed_request(self):
        reader, writer = await asyncio.open_connection("127.0.0.1", self.port)
        writer.write(
            b"POST /echo/post HTTP/1.1\r\nHost: localhost\r\n"
            b"Transfer-Encoding: chunked\r\nConnection: close\r\n\r\n"
            b"7\r\n{\"a\":1}\r\n0\r\n\r\n"
        )
        await writer.drain()
        status, body = await self.read_response(reader)
        self.assertEqual(status, b"HTTP/1.1 200 OK")
        self.assertEqual(json.loads(body), {"a": 1})
        writer.close()
        await writer.wait_closed()

        reader, writer = await asyncio.open_connection("127.0.0.1", self.port)
        writer.write(b"not an HTTP request\r\n\r\n")
        await writer.drain()
        status, _ = await self.read_response(reader)
        self.assertEqual(status, b"HTTP/1.1 400 Bad Request")
        writer.close()
        await writer.wait_closed()

    async def test_generated_crud_over_http(self):
        from generator import Database, Methods
        import sqlalchemy

        database = Database(database=":memory:", db_type="sqlite", threads=1)
        table = sqlalchemy.Table(
            "items", sqlalchemy.MetaData(),
            sqlalchemy.Column("id", sqlalchemy.Integer, primary_key=True),
            sqlalchemy.Column("name", sqlalchemy.String),
        )
        table.metadata.create_all(database.engine())
        methods = Methods.__new__(Methods)
        meta = {"recieve": [{"name": "id", "type": int}], "json": True, "return": [], "table": table}
        self.server.router.add_get(
            methods.make_get({"method_return": ["id,INTEGER", "name,VARCHAR"]},
                             "id", database.connection(), table, []), "items/get", meta,
        )
        self.server.router.add_post(
            methods.make_post({"method_return": ["CREATED,201"]}, database.connection(), table),
            "items/post",
        )
        self.server.router.add_put(
            methods.make_put({"method_return": ["UPDATED,200"]}, "id", database.connection(), table),
            "items/put", meta,
        )
        self.server.router.add_patch(
            methods.make_patch({"method_return": ["PATCHED,200"]}, "id", database.connection(), table),
            "items/patch", meta,
        )
        self.server.router.add_delete(
            methods.make_delete({"method_return": ["DELETED,200"]}, "id", database.connection(), table),
            "items/delete", meta,
        )

        async def request(method, path, body=b""):
            reader, writer = await asyncio.open_connection("127.0.0.1", self.port)
            writer.write(
                f"{method} /items/{path} HTTP/1.1\r\nHost: localhost\r\n"
                f"Connection: close\r\nContent-Length: {len(body)}\r\n\r\n".encode("ascii") + body
            )
            await writer.drain()
            status, data = await self.read_response(reader)
            writer.close()
            await writer.wait_closed()
            return status, json.loads(data)

        status, created = await request("POST", "post", b'{"name":"first"}')
        self.assertEqual(status, b"HTTP/1.1 201 Created")
        self.assertEqual(created["id"], 1)
        self.assertEqual((await request("PUT", "put?id=1", b'{"name":"second"}'))[0], b"HTTP/1.1 200 OK")
        self.assertEqual((await request("PATCH", "patch?id=1", b'{"name":"third"}'))[0], b"HTTP/1.1 200 OK")
        self.assertEqual((await request("GET", "get?id=1"))[1][0]["name"], "third")
        self.assertEqual((await request("DELETE", "delete?id=1"))[0], b"HTTP/1.1 200 OK")
        self.assertTrue((await request("GET", "get?id=1"))[0].startswith(b"HTTP/1.1 404"))
        database.engine().dispose()


if __name__ == "__main__":
    unittest.main()

