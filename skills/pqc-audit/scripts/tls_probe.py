#!/usr/bin/env python3
"""Probe TLS endpoints for post-quantum readiness.

For each host[:port] it reports:
  - whether the name resolves and a handshake completes
  - the TLS version and the key-exchange group negotiated with this OpenSSL's defaults
  - whether the server accepts the hybrid X25519MLKEM768 group when that is the only one offered
  - every certificate in the chain: subject, key type and size, CA flag, expiry
    (plus the root from the local trust store, when Python can build the verified chain)

It makes at most three TLS handshakes per host and nothing else: no scanning, no load.
Point it only at hosts you own or operate.

Requires the `openssl` CLI, OpenSSL 3.5 or later (older versions and LibreSSL cannot
offer ML-KEM). Set OPENSSL=/path/to/openssl to pick a specific binary. Stdlib only.

Usage:
  python3 tls_probe.py api.example.com app.example.com:8443
  python3 tls_probe.py --file hosts.txt            # one host[:port] per line, # comments ok
  python3 tls_probe.py --starttls postgres db.example.com:5432
  python3 tls_probe.py --json api.example.com
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import socket
import ssl
import subprocess
import sys
from datetime import datetime, timezone

HYBRID_GROUP = "X25519MLKEM768"
PEM_RE = re.compile(r"-----BEGIN CERTIFICATE-----.+?-----END CERTIFICATE-----", re.S)


def find_openssl() -> str:
    exe = os.environ.get("OPENSSL") or shutil.which("openssl")
    if not exe:
        sys.exit("error: openssl CLI not found (set OPENSSL=/path/to/openssl)")
    out = subprocess.run([exe, "version"], capture_output=True, text=True).stdout.strip()
    m = re.match(r"OpenSSL (\d+)\.(\d+)", out)
    if not m or (int(m.group(1)), int(m.group(2))) < (3, 5):
        sys.exit(
            f"error: {exe} is '{out}'. ML-KEM needs OpenSSL >= 3.5 (LibreSSL cannot do it).\n"
            "  macOS:  brew install openssl@3 && OPENSSL=$(brew --prefix openssl@3)/bin/openssl python3 tls_probe.py ...\n"
            "  docker: docker run --rm -v \"$PWD\":/w -w /w debian:trixie-slim sh -c "
            "'apt-get -qq update && apt-get -qq install -y openssl python3 ca-certificates >/dev/null "
            "&& python3 tls_probe.py HOST'"
        )
    return exe


def parse_target(raw: str) -> tuple[str, int]:
    raw = raw.strip()
    raw = re.sub(r"^[a-z]+://", "", raw).split("/")[0]
    if raw.startswith("["):  # [v6]:port
        host, _, port = raw[1:].partition("]")
        return host, int(port.lstrip(":") or 443)
    if raw.count(":") == 1:
        host, port = raw.split(":")
        return host, int(port)
    return raw, 443


def s_client(exe: str, host: str, port: int, extra: list[str], timeout: float) -> str:
    cmd = [exe, "s_client", "-connect", f"{host}:{port}", "-servername", host] + extra
    try:
        p = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=timeout)
        return p.stdout + p.stderr
    except subprocess.TimeoutExpired:
        return "__TIMEOUT__"


def parse_handshake(out: str) -> dict:
    if out == "__TIMEOUT__":
        return {"ok": False, "error": "timeout"}
    proto = re.search(r"^\s*Protocol\s*:\s*(\S+)", out, re.M)
    proto = proto.group(1) if proto else None
    ok = bool(proto) and proto != "(NONE)" and not re.search(r"Cipher\s+(?:is|:)\s+(?:\(NONE\)|0000)", out)
    group = re.search(r"Negotiated TLS1\.3 group:\s*(\S+)", out)
    if group:
        group = group.group(1)
    else:
        tmp = re.search(r"(?:Peer|Server) Temp Key:\s*([^,\n]+)", out)
        group = tmp.group(1).strip() if tmp else None
    verify = re.search(r"Verify return code:\s*(\d+)\s*\(([^)]*)\)", out)
    res = {"ok": ok, "protocol": proto if ok else None, "group": group if ok else None}
    if verify:
        res["verify"] = "ok" if verify.group(1) == "0" else verify.group(2)
    if not ok:
        err = re.search(r"(Connection refused|Connection timed out|No route to host|"
                        r"handshake failure|alert [a-z ]+|unknown protocol|wrong version number|"
                        r"errno=\d+)", out, re.I)
        res["error"] = err.group(1).strip().lower() if err else "handshake failed"
    return res


def describe_cert(exe: str, pem: str) -> dict:
    p = subprocess.run([exe, "x509", "-noout", "-subject", "-issuer", "-enddate", "-text"],
                       input=pem, capture_output=True, text=True)
    t = p.stdout
    subj = re.search(r"^subject=\s*(.*)$", t, re.M)
    issuer = re.search(r"^issuer=\s*(.*)$", t, re.M)
    end = re.search(r"^notAfter=(.*)$", t, re.M)
    alg = re.search(r"Public Key Algorithm:\s*(\S+)", t)
    bits = re.search(r"Public-Key:\s*\((\d+) bit\)", t)
    curve = re.search(r"NIST CURVE:\s*(\S+)", t) or re.search(r"ASN1 OID:\s*(\S+)", t)
    sig = re.search(r"Signature Algorithm:\s*(\S+)", t)
    is_ca = bool(re.search(r"CA:TRUE", t))
    alg_s = alg.group(1) if alg else "?"
    if alg_s == "id-ecPublicKey":
        c = curve.group(1) if curve else "?"
        key = "EC " + {"prime256v1": "P-256", "secp384r1": "P-384", "secp521r1": "P-521"}.get(c, c)
    elif alg_s == "rsaEncryption":
        key = f"RSA {bits.group(1)}" if bits else "RSA"
    else:
        key = alg_s
    days_left = None
    if end:
        try:
            exp = datetime.strptime(end.group(1).strip(), "%b %d %H:%M:%S %Y %Z").replace(tzinfo=timezone.utc)
            days_left = (exp - datetime.now(timezone.utc)).days
        except ValueError:
            pass
    return {
        "subject": subj.group(1).strip() if subj else "?",
        "issuer": issuer.group(1).strip() if issuer else "?",
        "key": key,
        "signature": sig.group(1) if sig else "?",
        "ca": is_ca,
        "self_signed": bool(subj and issuer and subj.group(1).strip() == issuer.group(1).strip()),
        "days_left": days_left,
    }


def verified_chain_pems(host: str, port: int, timeout: float) -> list[str] | None:
    """Full verified chain incl. the trust-store root (Python >= 3.13); None if unavailable."""
    ctx = ssl.create_default_context()
    if not hasattr(ssl.SSLSocket, "get_verified_chain"):
        return None
    try:
        with socket.create_connection((host, port), timeout=timeout) as sock:
            with ctx.wrap_socket(sock, server_hostname=host) as tls:
                chain = tls.get_verified_chain()
        return [ssl.DER_cert_to_PEM_cert(c if isinstance(c, bytes) else c.public_bytes(ssl._ssl.ENCODING_DER))
                for c in chain]
    except Exception:
        return None


def flags_for(r: dict) -> list[str]:
    f = []
    if not r.get("resolves"):
        return ["no-dns"]
    if not r["default"]["ok"]:
        return ["no-handshake"]
    if r["default"].get("protocol") != "TLSv1.3":
        f.append("not-tls1.3")
    if r.get("hybrid_pq") is False:
        f.append("no-hybrid-pq")
    elif r.get("hybrid_pq") is None:
        f.append("hybrid-unmeasured")
    elif r.get("hybrid_only", {}).get("status") == "rejected":
        f.append("inconsistent-handshakes")
    if r["default"].get("verify") not in (None, "ok"):
        f.append("chain-does-not-verify")
    for i, c in enumerate(r["chain"]):
        if (c["ca"] or i > 0) and c["key"] == "EC P-256":
            f.append("ca-key-ec-p256")
        if c["key"].startswith("RSA ") and int(c["key"].split()[1]) < 2048:
            f.append("rsa-under-2048")
    leaf = r["chain"][0] if r["chain"] else None
    if leaf and leaf["days_left"] is not None and leaf["days_left"] < 30:
        f.append("leaf-expires-<30d")
    return sorted(set(f))


def hybrid_result(default: dict, forced: dict) -> tuple[bool | None, dict]:
    """Keep positive observations even when a second connection fails."""
    group = (default.get("group") or "").upper()
    seen = group in {HYBRID_GROUP, "SECP256R1MLKEM768", "SECP384R1MLKEM1024"}
    if forced["ok"] and (forced.get("group") or "").upper() == HYBRID_GROUP:
        return True, {"status": "accepted"}
    # A TLS alert is evidence about this offer, not a permanent server property.
    # Refusals, transport errors and missing parser fields are inconclusive.
    reason = forced.get("error", "requested group not observed")
    if not forced["ok"] and reason == "alert handshake failure":
        classical = group in {"X25519", "X448", "SECP256R1", "PRIME256V1", "SECP384R1", "SECP521R1", "P-256", "P-384", "P-521"}
        rejected = default.get("protocol") == "TLSv1.3" and classical
        return (True if seen else False if rejected else None), {"status": "rejected", "reason": reason}
    return (True if seen else None), {"status": "unknown", "reason": reason}


def probe(exe: str, raw: str, starttls: str | None, timeout: float) -> dict:
    host, port = parse_target(raw)
    r: dict = {"target": f"{host}:{port}", "resolves": True, "hybrid_pq": None,
               "hybrid_only": {"status": "not attempted"}}
    try:
        socket.getaddrinfo(host, port)
    except socket.gaierror:
        r["resolves"] = False
        r["flags"] = flags_for(r)
        return r
    st = ["-starttls", starttls] if starttls else []
    out = s_client(exe, host, port, st + ["-showcerts"], timeout)
    r["default"] = parse_handshake(out)
    pems = PEM_RE.findall(out) if out != "__TIMEOUT__" else []
    r["chain"] = [describe_cert(exe, p) for p in pems]
    if r["default"]["ok"]:
        only_pq = parse_handshake(s_client(exe, host, port, st + ["-groups", HYBRID_GROUP], timeout))
        r["hybrid_pq"], r["hybrid_only"] = hybrid_result(r["default"], only_pq)
        if not starttls:
            full = verified_chain_pems(host, port, timeout)
            if full and len(full) > len(pems):
                root = describe_cert(exe, full[-1])
                root["from_trust_store"] = True
                r["chain"].append(root)
    r["flags"] = flags_for(r)
    return r


def to_markdown(results: list[dict]) -> str:
    lines = ["| target | protocol | negotiated group | hybrid PQ observed | hybrid-only offer | chain (leaf → root) | flags |",
             "|---|---|---|---|---|---|---|"]
    for r in results:
        d = r.get("default", {})
        chain = " → ".join(
            f"{c['key']}{' (CA)' if c['ca'] else ''}{' [trust store]' if c.get('from_trust_store') else ''}"
            for c in r.get("chain", []))
        attempt = r["hybrid_only"]
        detail = attempt["status"] + (" (" + attempt["reason"] + ")" if "reason" in attempt else "")
        lines.append("| {} | {} | {} | {} | {} | {} | {} |".format(
            r["target"], d.get("protocol") or d.get("error") or "-", d.get("group") or "-",
            {True: "yes", False: "no"}.get(r.get("hybrid_pq"), "unknown"), detail, chain or "-",
            ", ".join(r["flags"]) or "none"))
    lines.append("")
    for r in results:
        for i, c in enumerate(r.get("chain", [])):
            lines.append(f"- {r['target']} cert[{i}] {c['key']} sig={c['signature']} ca={c['ca']} "
                         f"days_left={c['days_left']} subject={c['subject']}")
    return "\n".join(lines)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("targets", nargs="*", help="host or host:port (https:// prefixes are stripped)")
    ap.add_argument("--file", help="file with one host[:port] per line")
    ap.add_argument("--starttls", help="protocol for openssl -starttls, e.g. postgres, smtp, imap, ldap")
    ap.add_argument("--timeout", type=float, default=10.0)
    ap.add_argument("--json", action="store_true", help="print JSON instead of a markdown table")
    a = ap.parse_args()
    targets = list(a.targets)
    if a.file:
        with open(a.file) as fh:
            targets += [ln.split("#")[0].strip() for ln in fh if ln.split("#")[0].strip()]
    if not targets:
        ap.error("give at least one target")
    exe = find_openssl()
    results = [probe(exe, t, a.starttls, a.timeout) for t in targets]
    print(json.dumps(results, indent=2) if a.json else to_markdown(results))


if __name__ == "__main__":
    main()
