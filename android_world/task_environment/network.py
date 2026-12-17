"""Verify HTTPS through a TCP connection opened by Android's netcat."""

import http.client
import shlex
import socket
import ssl
import subprocess
from urllib.parse import urlsplit


def verify(adb, network):
    url = urlsplit(network["check_url"])
    target = url.hostname
    port = url.port or 443
    proxy = network.get("proxy_port")
    endpoint = (network["proxy_host"], proxy) if proxy else (target, port)
    peer, local = socket.socketpair()
    try:
        with subprocess.Popen(
            [*adb, "shell", "-T", shlex.join(["nc", "-w", "20", "-W", "20", endpoint[0], str(endpoint[1])])],
            stdin=peer, stdout=peer, stderr=subprocess.DEVNULL,
        ) as proc:
            peer.close()
            try:
                local.settimeout(20)
                if proxy:
                    authority = f"{target}:{port}"
                    local.sendall(f"CONNECT {authority} HTTP/1.1\r\nHost: {authority}\r\n\r\n".encode())
                    response = http.client.HTTPResponse(local)
                    response.begin()
                    response.close()
                    if response.status != 200:
                        raise RuntimeError(f"Proxy CONNECT returned {response.status}")
                with ssl.create_default_context().wrap_socket(local, server_hostname=target) as tls:
                    resource = url.path or "/"
                    if url.query:
                        resource += "?" + url.query
                    tls.sendall(f"GET {resource} HTTP/1.1\r\nHost: {url.netloc}\r\nConnection: close\r\n\r\n".encode("ascii"))
                    response = http.client.HTTPResponse(tls)
                    response.begin()
                    response.close()
                    if not 200 <= response.status < 400:
                        raise RuntimeError(f"Network check returned HTTP {response.status}")
                    return response.status
            except (OSError, http.client.HTTPException) as exc:
                host, endpoint_port = endpoint
                raise RuntimeError(
                    f"Android HTTPS check for {target} via {host}:{endpoint_port} failed: {exc}"
                ) from exc
            finally:
                proc.kill()
    finally:
        peer.close()
        local.close()
