"""pytest plugin: block every network connection except loopback and Unix sockets.
Used by the repository check that runs the Tier 1 suite offline (`-p tests.no_network_plugin`).
Loopback stays open because asyncio on Windows builds its wake-up socket pair on 127.0.0.1.
"""
import socket
_LOCAL = {"127.0.0.1", "::1", "localhost", "", None}
class NetworkBlocked(RuntimeError):
    pass
def _host(address):
    if isinstance(address, tuple) and address:
        return address[0]
    return None if not isinstance(address, str) else address
def _guard_connect(original):
    def connect(self, address, *args, **kwargs):
        if self.family != getattr(socket, "AF_UNIX", -1) and _host(address) not in _LOCAL:
            raise NetworkBlocked(f"network access is blocked in tests: {_host(address)!r}")
        return original(self, address, *args, **kwargs)
    return connect
def _guard_getaddrinfo(original):
    def getaddrinfo(host, *args, **kwargs):
        if host not in _LOCAL:
            raise NetworkBlocked(f"DNS lookup is blocked in tests: {host!r}")
        return original(host, *args, **kwargs)
    return getaddrinfo
socket.socket.connect = _guard_connect(socket.socket.connect)          # type: ignore[assignment]
socket.socket.connect_ex = _guard_connect(socket.socket.connect_ex)    # type: ignore[assignment]
socket.getaddrinfo = _guard_getaddrinfo(socket.getaddrinfo)            # type: ignore[assignment]
