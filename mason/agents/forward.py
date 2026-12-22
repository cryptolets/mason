"""
The sandbox side of an agent's network access. It connects localhost to the proxy socket.
CLIs expect a proxy at a network address, but the sandbox can reach only the socket file.
"""
import socket
import subprocess
import threading

from mason.const import PROXY_PORT, PROXY_SOCKET


def copy(src: socket.socket, dst: socket.socket) -> None:
    """
    Copy bytes from src to dst until src has no more data.
    """
    try:
        while True:
            data = src.recv(65536)
            if not data:
                break
            dst.sendall(data)
    except OSError:
        pass

    # Tell the other side that no more data follows. It can still reply.
    try:
        dst.shutdown(socket.SHUT_WR)
    except OSError:
        pass


def relay(a: socket.socket, b: socket.socket) -> None:
    """
    Copy bytes in both directions until both sides finish.
    """
    back = threading.Thread(target=copy, args=(b, a), daemon=True)
    back.start()
    copy(a, b)
    back.join()


def forward(client: socket.socket) -> None:
    """
    Connect one CLI connection to the proxy socket.
    """
    with client, socket.socket(socket.AF_UNIX) as proxy:
        try:
            proxy.connect(str(PROXY_SOCKET))
        except OSError:
            return
        relay(client, proxy)


def accept(server: socket.socket) -> None:
    """
    Wait for CLI connections. Give each one its own thread, so that a slow reply does not block others.
    """
    while True:
        client, _ = server.accept()
        threading.Thread(target=forward, args=(client,), daemon=True).start()


def run(command: list[str]) -> int:
    """
    Start the forwarder in the background, run the command and return its exit code.
    """
    server = socket.create_server(("127.0.0.1", PROXY_PORT), backlog=128)
    threading.Thread(target=accept, args=(server,), daemon=True).start()

    code = subprocess.run(command).returncode
    return code if code >= 0 else 128 - code  # shell convention for signals
