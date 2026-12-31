#!/usr/bin/env python3
"""Report which TLS key exchange a Python runtime negotiates on outbound HTTPS.

Run it with the interpreter your application actually runs, inside the application's image,
because the answer depends on the OpenSSL that interpreter links, not on your laptop:

  docker run --rm -v "$PWD/scripts:/s:ro" --entrypoint python3 IMAGE -I /s/outbound_kex.py --host HOST
  kubectl exec -i deploy/APP -- python3 -I - --host HOST < outbound_kex.py

It prints the linked OpenSSL, then the group negotiated with an endpoint that supports hybrid
post-quantum key exchange:
  - Python >= 3.15: SSLSocket.group() reports it directly (documented API).
  - Older Python: only with --cloudflare-trace, read the `kex=` line of https://www.cloudflare.com/cdn-cgi/trace
    (works today but is not a documented Cloudflare interface; treat as best effort).

Exit code: 0 = hybrid PQ negotiated, 1 = classical only, 2 = could not measure.
Stdlib only; one HTTPS request.
"""
from __future__ import annotations

import argparse
import socket
import ssl
import sys
import urllib.request


def via_group_api(host: str, timeout: float) -> str | None:
    if not hasattr(ssl.SSLSocket, "group"):
        return None
    ctx = ssl.create_default_context()
    with socket.create_connection((host, 443), timeout=timeout) as sock:
        with ctx.wrap_socket(sock, server_hostname=host) as tls:
            return tls.group()


def via_trace(timeout: float) -> str | None:
    body = urllib.request.urlopen("https://www.cloudflare.com/cdn-cgi/trace", timeout=timeout).read().decode()
    for line in body.splitlines():
        if line.startswith("kex="):
            return line.split("=", 1)[1].strip()
    return None


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    endpoint = ap.add_mutually_exclusive_group(required=True)
    endpoint.add_argument("--host", help="authorized project hostname for SSLSocket.group()")
    endpoint.add_argument("--cloudflare-trace", action="store_true",
                          help="explicitly request a separate public Cloudflare test")
    ap.add_argument("--timeout", type=float, default=10.0)
    a = ap.parse_args()

    print(f"python:  {sys.version.split()[0]}")
    print(f"openssl: {ssl.OPENSSL_VERSION}")
    group, method = None, None
    try:
        if a.cloudflare_trace:
            group, method = via_trace(a.timeout), "cloudflare cdn-cgi/trace kex= (best effort)"
        else:
            group = via_group_api(a.host, a.timeout)
            method = f"SSLSocket.group() against {a.host}"
    except Exception as exc:  # network policy, proxy, DNS: report, do not guess
        print(f"result:  could not measure ({type(exc).__name__})")
        return 2
    if not group:
        print("result:  could not measure (no group reported)")
        return 2
    pq = "MLKEM" in group.upper()
    print(f"group:   {group}   [{method}]")
    print(f"result:  {'hybrid post-quantum key exchange' if pq else 'classical key exchange only'}")
    return 0 if pq else 1


if __name__ == "__main__":
    sys.exit(main())
