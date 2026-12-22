"""
The host side of an agent's network access. It connects a trial only to its provider hosts.
"""
import logging
import socket
import threading
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from socketserver import ThreadingMixIn, UnixStreamServer
from typing import Iterator

from mason.agents.forward import relay

logger = logging.getLogger('mason')


class Handler(BaseHTTPRequestHandler):
    """
    Handle one connection from the sandbox. The server creates one Handler for each connection.
    """
    rbufsize = 0  # a buffer can hold bytes that belong to the relay

    def do_CONNECT(self):
        """
        Connect the sandbox to the host that it asks for, or refuse.
        """
        host, _, port = self.path.rpartition(":")
        if host.lower() not in self.server.hosts or port != "443":
            logger.warning("Trial %s: proxy refused %s", self.server.trial_id, self.path)
            self.send_error(403)
            return

        try:
            upstream = socket.create_connection((host, 443), timeout=30)
        except OSError as error:
            logger.warning("Trial %s: no connection to %s: %s", self.server.trial_id, host, error)
            self.send_error(502)
            return

        with upstream:
            # The model can think for a long time without data.
            upstream.settimeout(None)
            self.send_response(200)
            self.end_headers()
            relay(self.connection, upstream)

    def log_message(self, format, *args):
        """
        Do not print a line for each request, which is the default.
        """


class ProxyServer(ThreadingMixIn, UnixStreamServer):
    """
    Listen on a socket file and handle each connection in its own thread.
    """
    daemon_threads = True
    request_queue_size = 128


@contextmanager
def proxy(sockets: Path, hosts: list[str], trial_id: str) -> Iterator[None]:
    """
    Serve sockets/proxy.sock while a trial runs. Connect only to port 443 of hosts.
    The traffic stays encrypted, so the proxy sees only the host name.
    """
    with ProxyServer(str(sockets / "proxy.sock"), Handler) as server:
        server.hosts = hosts
        server.trial_id = trial_id

        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            yield
        finally:
            server.shutdown()
