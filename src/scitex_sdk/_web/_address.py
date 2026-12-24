"""An address and port as a URL writes them."""


def url_host(host: str) -> str:
    """``host``, with the brackets that a URL needs around an IPv6 address."""
    return f"[{host}]" if ":" in host and not host.startswith("[") else host


def host_port(host: str, port: int) -> str:
    """``127.0.0.1:8050`` or ``[::1]:8050``."""
    return f"{url_host(host)}:{port}"
