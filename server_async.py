"""Optional HTTP/1 engine using httptools and uvloop."""

import asyncio
import logging
import mimetypes
from collections import deque

import httptools


_LOG = logging.getLogger(__name__)
_MAX_HEADERS = 64 * 1024
_MAX_PENDING = 16


class _ResponseBuffer:
    def __init__(self):
        self.data = bytearray()

    def sendall(self, data):
        self.data.extend(data)


def _render(server, method, target, version, headers, body, keep_alive):
    head = f"{method} {target} HTTP/{version}\r\n" + "".join(
        f"{name}: {value}\r\n" for name, value in headers
    )
    params = [head, body.decode("utf-8")] if method in ("POST", "PUT", "PATCH") else [head]
    suburl = server.get_url(params)
    path = suburl[0]
    static_file = None if server._is_api_route(path) else server.safe_static_path("htdocs", path)
    if not static_file and path in server.router.page_urls:
        static_file = server.safe_static_path("htdocs", server.router.page_urls[path])
        if not static_file:
            return _plain_response(404, b"Not Found", b"", False)
    if static_file:
        with open(static_file, "rb") as file:
            data = file.read()
        content_type = mimetypes.guess_type(static_file)[0] or "application/octet-stream"
        return _plain_response(200, b"OK", data, keep_alive, content_type)

    result = server.handle_request(method, suburl, params)
    if not isinstance(result, tuple) or len(result) < 2:
        raise RuntimeError("APY handler did not return a response and status")
    response, status = result[:2]
    if response == "OPTIONS":
        return _plain_response(200, b"OK", b"", keep_alive)
    output = _ResponseBuffer()
    server.sender(output, response, status, keep_alive=keep_alive)
    if not output.data:
        raise RuntimeError("APY failed to serialize the response")
    return bytes(output.data)


def _plain_response(code, reason, body, keep_alive, content_type="application/json"):
    from server import Server
    return b"".join((
        b"HTTP/1.1 ", str(code).encode("ascii"), b" ", reason, b"\r\n",
        b"Content-Type: ", content_type.encode("ascii"), b"\r\n",
        b"Content-Length: ", str(len(body)).encode("ascii"), b"\r\n",
        Server._HEAD_KEEP_ALIVE if keep_alive else Server._HEAD_CLOSE,
        Server._CORS_HEADERS,
        b"\r\n", body,
    ))


class _RequestTooLarge(Exception):
    pass


class HttpProtocol(asyncio.Protocol):
    def __init__(self, server):
        self.server = server
        self.transport = None
        self.parser = httptools.HttpRequestParser(self)
        self.pending = deque()
        self.task = None
        self.failed = False
        self.too_large = False
        self.expectation_failed = False
        self.writable = asyncio.Event()
        self.writable.set()

    def connection_made(self, transport):
        self.transport = transport

    def pause_writing(self):
        self.writable.clear()

    def resume_writing(self):
        self.writable.set()

    def connection_lost(self, _exc):
        self.pending.clear()
        self.writable.set()

    def on_message_begin(self):
        self.url = b""
        self.headers = []
        self.header_size = 0
        self.body = bytearray()

    def on_url(self, url):
        self.url += url
        if len(self.url) > _MAX_HEADERS:
            self.too_large = True
            raise _RequestTooLarge()

    def on_header(self, name, value):
        self.header_size += len(name) + len(value)
        if self.header_size > _MAX_HEADERS:
            self.too_large = True
            raise _RequestTooLarge()
        self.headers.append((name.decode("latin-1"), value.decode("latin-1")))

    def on_body(self, body):
        if len(self.body) + len(body) > int(self.server.MAX_REQUEST_SIZE * 1024 * 1024):
            self.too_large = True
            raise _RequestTooLarge()
        self.body.extend(body)

    def on_headers_complete(self):
        expect = None
        for name, value in self.headers:
            if name.lower() == "content-length" and int(value) > int(
                    self.server.MAX_REQUEST_SIZE * 1024 * 1024):
                self.too_large = True
                raise _RequestTooLarge()
            if name.lower() == "expect":
                expect = value.lower().strip()
        if expect == "100-continue":
            self.pending.append((100, b"Continue", None))
            if self.task is None:
                self.task = asyncio.create_task(self._respond())
        elif expect:
            self.expectation_failed = True
            raise ValueError("Unsupported Expect header")

    def on_message_complete(self):
        if len(self.pending) >= _MAX_PENDING:
            self.too_large = True
            raise _RequestTooLarge()
        self.pending.append((
            self.parser.get_method().decode("ascii"),
            self.url.decode("utf-8"),
            self.parser.get_http_version(),
            self.headers,
            bytes(self.body),
            self.parser.should_keep_alive(),
        ))
        if self.task is None:
            self.task = asyncio.create_task(self._respond())

    def data_received(self, data):
        if self.failed:
            return
        try:
            self.parser.feed_data(data)
        except _RequestTooLarge:
            self._fail(413, b"Content Too Large")
        except (httptools.HttpParserError, UnicodeDecodeError):
            if self.too_large:
                self._fail(413, b"Content Too Large")
            elif self.expectation_failed:
                self._fail(417, b"Expectation Failed")
            else:
                self._fail(400, b"Bad Request")

    def _fail(self, code, reason):
        self.failed = True
        self.pending.append((code, reason))
        if self.task is None:
            self.task = asyncio.create_task(self._respond())

    async def _respond(self):
        try:
            while self.pending and not self.transport.is_closing():
                request = self.pending.popleft()
                if len(request) == 2:
                    self.transport.write(_plain_response(request[0], request[1], b"", False))
                    self.transport.close()
                    break
                if len(request) == 3:
                    self.transport.write(b"HTTP/1.1 100 Continue\r\n\r\n")
                    await self.writable.wait()
                    continue
                keep_alive = request[-1]
                try:
                    if self.server.executor is None:
                        response = _render(self.server, *request)
                    else:
                        loop = asyncio.get_running_loop()
                        response = await loop.run_in_executor(
                            self.server.executor, _render, self.server, *request
                        )
                except UnicodeDecodeError:
                    response = _plain_response(400, b"Bad Request", b"", False)
                    keep_alive = False
                except Exception:
                    _LOG.exception("Error processing HTTP request")
                    response = _plain_response(500, b"Internal Server Error", b"", False)
                    keep_alive = False
                if self.transport.is_closing():
                    break
                self.transport.write(response)
                await self.writable.wait()
                if not keep_alive:
                    self.transport.close()
                    break
        finally:
            self.task = None


async def _serve(server, host, port):
    loop = asyncio.get_running_loop()
    listener = await loop.create_server(lambda: HttpProtocol(server), host, port)
    async with listener:
        await listener.serve_forever()


def run_async_http(server, host, port):
    try:
        import uvloop
    except ImportError as exc:
        raise RuntimeError("The async-http engine requires uvloop (Linux/macOS) and httptools; install .[async-http]") from exc
    with asyncio.Runner(loop_factory=uvloop.new_event_loop) as runner:
        runner.run(_serve(server, host, port))
