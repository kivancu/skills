#!/usr/bin/env python3
"""Static scan of a repository for post-quantum readiness and crypto-hygiene leads.

Finds, with file:line evidence:
  tls-verify-off     TLS certificate/hostname verification turned off (any language)
  tls-config-pin     key-exchange groups/curves pinned in config or code (blocks hybrid PQ defaults)
  datastore-plain    connection strings or settings that skip or weaken TLS to a datastore/broker
  base-image         container base images and their distro release (decides the system OpenSSL)
  bundled-tls        dependencies that ship their own TLS library instead of the system one
  weak-crypto        broken or weak primitives used where security may depend on them
  at-rest-crypto     where data is encrypted at rest (inventory: algorithm, key handling)
  secret-storage     fields/columns that look like they hold tokens or secrets (check: encrypted?)
  sample-secret      real-looking credentials in example/fixture/test files (value omitted)
  pq-vulnerable-sig  signature/key algorithms that a quantum computer breaks (inventory only)

Confirm every lead without displaying suspect source lines.
Only locations, rule descriptions and sample setting names are printed. No source lines.

Scans git-tracked files when run inside a git work tree (falls back to a directory walk),
skips vendored/generated directories, binaries and files over 2 MB. Stdlib only.

Usage:
  python3 scan_repo.py [PATH] [--json] [--only RULE,...] [--max-per-rule N]
"""
from __future__ import annotations

import argparse
import bisect
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from collections import defaultdict

SKIP_DIRS = {".git", "node_modules", "vendor", "venv", ".venv", "env", "dist", "build", "__pycache__",
             ".tox", ".mypy_cache", ".pytest_cache", "site-packages", "target", ".next", ".nuxt",
             "coverage", ".gradle", ".idea", "Pods", "DerivedData", ".terraform", "bower_components"}
SKIP_EXT = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".pdf", ".zip", ".gz", ".tgz", ".jar",
            ".class", ".so", ".dylib", ".dll", ".exe", ".bin", ".woff", ".woff2", ".ttf", ".otf",
            ".mp4", ".mov", ".mp3", ".lock", ".svg", ".min.js", ".map", ".pyc", ".parquet", ".pkl"}
DOC_PATH = re.compile(r"(^|/)(docs?|documentation)/|\.(md|mdx|rst|adoc)$", re.I)
TEST_PATH = re.compile(r"(^|/)(tests?|spec|__tests__|testdata|fixtures?)(/|$)|(_test|\.test|\.spec|test_)\w*\.",
                       re.I)

# Each rule: name, severity, regex, optional path filter, and "hints": lowercase literals of which
# at least one must occur in the file before the regex runs (keeps a 30k-file repo under a minute).
R = []


def rule(name, sev, pattern, hints, path=None, flags=re.I):
    R.append((name, sev, re.compile(pattern, flags), re.compile(path, re.I) if path else None, tuple(hints)))


# --- TLS verification disabled -------------------------------------------------------------
rule("tls-verify-off", "high", r"\bverify\s*=\s*False\b", ["verify"])
rule("tls-verify-off", "high", r"\bCERT_NONE\b|_create_unverified_context|check_hostname\s*=\s*False",
     ["cert_none", "_create_unverified_context", "check_hostname"])
rule("tls-verify-off", "high",
     r"\b(ssl|verify_ssl|ssl_verify|verify_certs?|ssl_cert_reqs)\s*[:=]\s*(False|None|0|['\"]none['\"])(?![\w.])",
     ["ssl", "verify_cert"])
rule("tls-verify-off", "medium", r"disable_warnings\(|InsecureRequestWarning", ["disable_warnings", "insecurerequestwarning"])
rule("tls-verify-off", "high", r"InsecureSkipVerify\s*:\s*true", ["insecureskipverify"])
rule("tls-verify-off", "high", r"rejectUnauthorized\s*:\s*false|NODE_TLS_REJECT_UNAUTHORIZED\s*=?\s*['\"]?0",
     ["rejectunauthorized", "node_tls_reject_unauthorized"])
rule("tls-verify-off", "high",
     r"NoopHostnameVerifier|ALLOW_ALL_HOSTNAME_VERIFIER|TrustAllStrategy|TrustSelfSignedStrategy|trustAllCerts|InsecureTrustManagerFactory",
     ["noophostnameverifier", "allow_all_hostname_verifier", "trustallstrategy", "trustselfsignedstrategy",
      "trustallcerts", "insecuretrustmanagerfactory"])
rule("tls-verify-off", "high",
     r"DangerousAcceptAnyServerCertificateValidator|ServerCertificateCustomValidationCallback\s*=.*=>\s*true",
     ["dangerousacceptany", "servercertificatecustomvalidationcallback"])
rule("tls-verify-off", "high",
     r"VERIFY_NONE|CURLOPT_SSL_VERIFY(PEER|HOST)\s*,\s*(false|0)|['\"]verify_peer['\"]\s*=>\s*false",
     ["verify_none", "curlopt_ssl_verify", "verify_peer"])
rule("tls-verify-off", "high", r"danger_accept_invalid_(certs|hostnames)\(\s*true\s*\)", ["danger_accept_invalid"])
rule("tls-verify-off", "medium",
     r"\bcurl\b[^\n#]*\s(-k|--insecure)\b|--no-check-certificate|-sslverify\s+false|GIT_SSL_NO_VERIFY",
     ["curl", "--no-check-certificate", "sslverify", "git_ssl_no_verify"])

# --- Pinned groups/curves (can silently block hybrid ML-KEM) --------------------------------
rule("tls-config-pin", "medium",
     r"\bssl_ecdh_curve\b|\bssl_groups\b|\bssl_conf_command\s+(Groups|Curves)|\bSSLOpenSSLConfCmd\s+(Groups|Curves)",
     ["ssl_ecdh_curve", "ssl_groups", "ssl_conf_command", "sslopensslconfcmd"])
rule("tls-config-pin", "medium",
     r"\bCurvePreferences\s*[:=]|\becdhCurve\s*:|\becdh_curves\b|jdk\.tls\.namedGroups|\bset_groups\(|\bset_ecdh_curve\(|\bKexAlgorithms\b|--curves\b",
     ["curvepreferences", "ecdhcurve", "ecdh_curves", "jdk.tls.namedgroups", "set_groups", "set_ecdh_curve",
      "kexalgorithms", "--curves"])
rule("tls-config-pin", "low",
     r"\bssl_protocols\b[^;\n]*TLSv1(\.[01])?\b(?!\.[23])|\bTLSv1_[01]\b|\bPROTOCOL_TLSv1(_1)?\b|MinVersion\s*:\s*tls\.VersionTLS1[01]",
     ["ssl_protocols", "tlsv1_", "protocol_tlsv1", "versiontls1"])

# --- Datastore / broker links without TLS ---------------------------------------------------
rule("datastore-plain", "medium", r"sslmode['\"]?\s*[=:]\s*['\"]?(disable|allow|prefer)\b", ["sslmode"])
rule("datastore-plain", "low", r"\bredis://[^\s'\"]+|\bamqp://[^\s'\"]+|\bnats://[^\s'\"]+|\bmqtt://[^\s'\"]+",
     ["redis://", "amqp://", "nats://", "mqtt://"])
rule("datastore-plain", "low", r"\bmongodb(\+srv)?://[^\s'\"]*(tls|ssl)=false", ["mongodb"])
rule("datastore-plain", "low", r"security\.protocol\s*[=:]\s*['\"]?PLAINTEXT|\bPLAINTEXT://", ["plaintext"])
rule("datastore-plain", "low", r"\bserver_tls_sslmode\s*=\s*(disable|allow|prefer)|\bclient_tls_sslmode\s*=\s*(disable|allow)",
     ["tls_sslmode"])
rule("datastore-plain", "low", r"(clickhouse|elasticsearch|opensearch|influx)[^\n]{0,80}http://", ["http://"])

# --- Base images and distro releases (system OpenSSL) ---------------------------------------
rule("base-image", "info", r"^\s*FROM\s+(--platform=\S+\s+)?\S+", ["from"],
     path=r"(Dockerfile|Containerfile|\.dockerfile)", flags=re.I | re.M)
rule("base-image", "info",
     r"\b(buster|bullseye|bookworm|trixie|bionic|focal|jammy|noble|alpine3\.\d+|ubi[789]|amazonlinux:2\b|centos:?7)\b",
     ["buster", "bullseye", "bookworm", "trixie", "bionic", "focal", "jammy", "noble", "alpine3", "ubi", "amazonlinux",
      "centos"],
     path=r"(\.ya?ml$|Dockerfile|Makefile|\.sh$|\.tf$|\.hcl$|\.toml$|Containerfile)")
rule("base-image", "info", r"\b(image|base_image|BASE_IMAGE|PYTHON_BASE_IMAGE)\s*[:=]\s*['\"]?[\w./-]+:[\w.-]+", ["image"],
     path=r"(\.ya?ml$|Dockerfile|\.tf$|\.hcl$|\.env)")

# --- Dependencies that bundle their own TLS stack ---------------------------------------------
rule("bundled-tls", "info",
     r"\b(psycopg2-binary|psycopg\[binary\]|psycopg-binary|grpcio|mysqlclient|pymongo\[(ocsp|encryption)\]|confluent-kafka|cryptography)\b",
     ["psycopg", "grpcio", "mysqlclient", "pymongo", "confluent-kafka", "cryptography"],
     path=r"(requirements[^/]*\.(txt|in)$|pyproject\.toml$|Pipfile$|setup\.(py|cfg)$|poetry\.lock$|uv\.lock$)")
rule("bundled-tls", "info", r"\b(native-tls|openssl-sys|rustls|ring|aws-lc-rs|boring)\b",
     ["native-tls", "openssl", "rustls", "ring", "aws-lc", "boring"], path=r"Cargo\.toml$")
rule("bundled-tls", "info", r"\b(bouncycastle|bcprov|conscrypt|netty-tcnative|wildfly-openssl)\b",
     ["bouncycastle", "bcprov", "conscrypt", "netty-tcnative", "wildfly-openssl"], path=r"(pom\.xml|\.gradle(\.kts)?)$")

# --- Weak primitives --------------------------------------------------------------------------
rule("weak-crypto", "low",
     r"\bhashlib\.(md5|sha1)\(|\bmd5\(|\bsha1\(|createHash\(\s*['\"](md5|sha1)['\"]|MessageDigest\.getInstance\(\s*['\"](MD5|SHA-?1)['\"]|crypto/(md5|sha1)\b",
     ["md5", "sha1", "sha-1"])
rule("weak-crypto", "high", r"\bMODE_ECB\b|AES/ECB|['\"]aes-\d+-ecb['\"]", ["ecb"])
rule("weak-crypto", "high", r"\b(DES|3DES|DESede|TripleDES|RC4|ARC4|Blowfish)\b", ["des", "rc4", "blowfish"], flags=0)
rule("weak-crypto", "high",
     r"(key_size|keySize|bits)\s*[=:]\s*(512|768|1024)\b|GenerateKey\([^)]*\b(512|1024)\)|generate_private_key\([^)]*\b(512|1024)\b",
     ["key_size", "keysize", "bits", "generatekey", "generate_private_key"])
rule("weak-crypto", "medium",
     r"\b(iv|nonce)\s*=\s*(b?['\"][^'\"]{8,}['\"]|bytes\(\s*16\s*\)|\[0\]\s*\*\s*\d+|new byte\[\d+\])", ["iv", "nonce"])
rule("weak-crypto", "medium",
     r"(token|secret|password|nonce|salt|otp)\w*\s*=[^\n]*?\b(Math\.random\(\)|random\.(random|randint|choice|choices)\(|rand\.Intn\()",
     ["math.random", "random.random", "random.randint", "random.choice", "rand.intn"])
rule("weak-crypto", "low", r"(password|secret|signature|hmac|api_key)\w*\s*==\s*\w+",
     ["password", "secret", "signature", "hmac", "api_key"], path=r"\.(py|js|ts|go|rb|php|java|kt|cs)$")

# --- At-rest crypto inventory -----------------------------------------------------------------
rule("at-rest-crypto", "info",
     r"\bFernet\b|\bMultiFernet\b|\bAESGCM\b|\bAESSIV\b|ChaCha20Poly1305|createCipheriv\(|Cipher\.getInstance\(|crypto/aes\b|\baes-(128|192|256)-(cbc|gcm|ctr)\b|EncryptedField|encrypted_fields|pgp_sym_encrypt|\bKMS\b.*(encrypt|decrypt)|\bvault\b.*transit",
     ["fernet", "aesgcm", "aessiv", "chacha20", "createcipheriv", "cipher.getinstance", "crypto/aes", "aes-",
      "encryptedfield", "encrypted_fields", "pgp_sym_encrypt", "kms", "transit"])

# --- Secret-looking storage -------------------------------------------------------------------
SECRET_HINTS = ["token", "api_key", "apikey", "secret", "private_key", "oauth_info", "credential", "password_plain"]
rule("secret-storage", "medium",
     r"(?<!encrypted_)(?<!hashed_)(?<!enc_)(access_token|refresh_token|api_key|apikey|client_secret|secret_key|private_key|oauth_info|credentials?|password_plain|webhook_secret)(?!\w*(version|_id\b|_ids\b|hash|fingerprint|prefix|digest|_enc\b|encrypted|cipher|last4|hint|expir|_at\b|_url|_name|_type))\w*\s*[:=]\s*(models\.\w*(Text|Char|JSON)Field|Column\(\s*(String|Text|JSON)|sa\.(String|Text|JSON)|mapped_column\(\s*(String|Text|JSON)|Field\(\s*str)",
     SECRET_HINTS, path=r"\.(py|rb)$")
rule("secret-storage", "medium", r"(?<!encrypted)(?<!hashed)(access_?token|refresh_?token|api_?key|client_?secret|secret|private_?key)(?!\w*(version|_id\b|_ids\b|hash|fingerprint|prefix|digest|_enc\b|encrypted|cipher|last4|hint|expir|_at\b|_url|_name|_type))\w*\s+(String|Json)\b",
     SECRET_HINTS, path=r"\.prisma$")
rule("secret-storage", "medium", r"(?<!encrypted_)(?<!hashed_)(access_token|refresh_token|api_key|client_secret|secret|private_key)(?!\w*(version|_id\b|_ids\b|hash|fingerprint|prefix|digest|_enc\b|encrypted|cipher|last4|hint|expir|_at\b|_url|_name|_type))\w*\s+(text|varchar|jsonb?)\b",
     SECRET_HINTS, path=r"\.sql$")

# --- Real-looking credentials in sample/fixture/test/doc files (masked) ----------------------
KNOWN_SECRET = re.compile(
    r"(AKIA[0-9A-Z]{16}|ASIA[0-9A-Z]{16}|sk_live_[0-9a-zA-Z]{16,}|rk_live_[0-9a-zA-Z]{16,}|xox[abprs]-[0-9A-Za-z-]{10,}|"
    r"gh[pousr]_[0-9A-Za-z]{30,}|github_pat_[0-9A-Za-z_]{30,}|AIza[0-9A-Za-z_-]{35}|glpat-[0-9A-Za-z_-]{20}|"
    r"sk-(proj-|ant-)?[0-9A-Za-z_-]{32,}|-----BEGIN (RSA |EC |OPENSSH |DSA |ENCRYPTED )?PRIVATE KEY-----)")
ENV_SAMPLE = re.compile(r"(\.env\.(example|sample|template|dist|defaults?)$|\.(example|sample|template|dist)$|(^|/)(fixtures?|seeds?)/)", re.I)
KV = re.compile(r"^\s*(export\s+)?([A-Za-z_][A-Za-z0-9_.-]*)\s*[:=]\s*['\"]?([^'\"\s#]+)")
SECRETY_KEY = re.compile(r"(key|secret|token|passw|pwd|credential|dsn|private|auth)", re.I)
PLACEHOLDER = re.compile(r"(changeme|change_me|example|placeholder|your[_-]|xxx+|\*\*\*|<|\$\{|dummy|fake|test|sample|todo|replace)", re.I)

# --- Quantum-vulnerable signatures / keys (inventory only) -----------------------------------
rule("pq-vulnerable-sig", "info",
     r"['\"](RS|PS|ES)(256|384|512)['\"]|['\"]EdDSA['\"]|\bSECP256R1\b|\bSECP384R1\b|\bEd25519\b|rsa\.generate_private_key|ec\.generate_private_key|ssh-keygen\b[^\n]*-t\s*(rsa|ecdsa|ed25519)",
     ["rs256", "rs384", "rs512", "ps256", "ps384", "ps512", "es256", "es384", "es512", "eddsa", "secp256r1",
      "secp384r1", "ed25519", "generate_private_key", "ssh-keygen"])


def tracked_files(root: str) -> list[str]:
    try:
        out = subprocess.run(["git", "-C", root, "ls-files", "-z"], capture_output=True, check=True).stdout
        files = [f for f in out.decode("utf-8", "replace").split("\0") if f]
        if files:
            return files
    except (subprocess.CalledProcessError, FileNotFoundError):
        pass
    found = []
    for dp, dns, fns in os.walk(root):
        dns[:] = [d for d in dns if d not in SKIP_DIRS]
        for fn in fns:
            found.append(os.path.relpath(os.path.join(dp, fn), root))
    return found


def skip(rel: str) -> bool:
    parts = rel.split("/")
    if any(p in SKIP_DIRS for p in parts[:-1]):
        return True
    low = rel.lower()
    return any(low.endswith(e) for e in SKIP_EXT)


DESCRIPTIONS = {
    "tls-verify-off": "Check certificate verification and warning settings",
    "tls-config-pin": "Check the configured group list",
    "datastore-plain": "Confirm link encryption and server enforcement",
    "base-image": "Check the runtime image and linked TLS library",
    "bundled-tls": "Verify the TLS stack used by this dependency",
    "weak-crypto": "Check whether this use is security-sensitive",
    "at-rest-crypto": "Inspect storage encryption and key handling",
    "secret-storage": "Check whether the stored value is protected",
    "pq-vulnerable-sig": "Inventory signing algorithm and owner",
}


PACKAGE = Path(__file__).resolve().parents[1]


def own_package(root: Path, path: Path) -> bool:
    # A project-local install is tooling, not application evidence. Do not hide
    # unrelated scripts, CI config or the host project's own fixtures.
    if (root in PACKAGE.parents and PACKAGE in path.parents
            and (PACKAGE / "SKILL.md").is_file()):
        return True
    parents = path.relative_to(root).parts
    for i, part in enumerate(parents[:-2]):
        if (part in (".agents", ".claude", ".gemini", ".codex")
                and parents[i+1:i+3] == ("skills", "pqc-audit")):
            folder = root.joinpath(*parents[:i+3])
            return (folder / "SKILL.md").is_file() and (folder / "scripts/scan_repo.py").is_file()
    return False


def scan(root: str, only: set[str] | None) -> list[dict]:
    hits = []
    root = Path(root).resolve()
    for rel in tracked_files(root):
        if skip(rel):
            continue
        path = root / rel
        try:
            if path.resolve() != path or own_package(root, path) or not path.is_file():
                continue
            if os.path.getsize(path) > 2_000_000:
                continue
            with open(path, "rb") as fh:
                data = fh.read()
        except (OSError, RuntimeError):
            continue
        if b"\0" in data[:4096]:
            continue
        text = data.decode("utf-8", "replace")
        # Blank out very long lines (minified bundles, JSON blobs): they are not code a human
        # wrote and they make line-oriented regexes slow. Line numbers stay intact.
        lines = [ln if len(ln) <= 2000 else "" for ln in text.split("\n")]
        text = "\n".join(lines)
        starts = [0]
        for ln in lines[:-1]:
            starts.append(starts[-1] + len(ln) + 1)
        where = "test" if TEST_PATH.search(rel) else "doc" if DOC_PATH.search(rel) else "code"
        low = text.lower()
        seen = set()  # one lead per (rule, line), however many patterns of that rule match it
        for name, sev, rx, pfilter, hints in R:
            if only and name not in only:
                continue
            if pfilter and not pfilter.search(rel):
                continue
            if hints and not any(h in low for h in hints):
                continue
            for m in rx.finditer(text):
                i = bisect.bisect_right(starts, m.start())  # 1-based line number
                if (name, i) in seen:
                    continue
                if name == "weak-crypto" and "usedforsecurity=false" in lines[i - 1].replace(" ", "").lower():
                    continue  # explicitly declared non-security use (checksums, cache keys)
                seen.add((name, i))
                hits.append({"rule": name, "severity": sev, "file": rel, "line": i,
                             "where": where, "text": DESCRIPTIONS[name]})
        if (not only or "sample-secret" in only) and where != "doc" and (ENV_SAMPLE.search(rel) or where == "test"):
            for i, ln in enumerate(lines, 1):
                kv = KV.match(ln)
                if not kv:
                    continue
                key, val = kv.group(2), kv.group(3)
                if PLACEHOLDER.search(val) or len(val) < 16 or "://" in val:
                    continue
                known = KNOWN_SECRET.search(val)
                # Generic rule only for env-style sample files: a secret-named key holding a
                # long mixed value. In tests that pattern is mostly fake data, so require a known format.
                generic = (ENV_SAMPLE.search(rel) and SECRETY_KEY.search(key)
                           and re.search(r"\d", val) and re.search(r"[A-Za-z]", val) and len(val) >= 20)
                if known or generic:
                    hits.append({"rule": "sample-secret", "severity": "high", "file": rel, "line": i, "where": where,
                                 "text": f"Check sample setting {key} (value withheld)"})
    return hits


SEV_RANK = {"high": 0, "medium": 1, "low": 2, "info": 3}


def top_sev(rows: list[dict]) -> str:
    return min((h["severity"] for h in rows), key=SEV_RANK.get)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("path", nargs="?", default=".")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--only", help="comma-separated rule names")
    ap.add_argument("--max-per-rule", type=int, default=40, help="cap lines printed per rule (JSON is never capped)")
    a = ap.parse_args()
    only = set(a.only.split(",")) if a.only else None
    hits = scan(a.path, only)
    if a.json:
        print(json.dumps(hits, indent=2))
        return
    by = defaultdict(list)
    for h in hits:
        by[h["rule"]].append(h)
    order = ["tls-verify-off", "sample-secret", "secret-storage", "weak-crypto", "datastore-plain",
             "tls-config-pin", "base-image", "bundled-tls", "at-rest-crypto", "pq-vulnerable-sig"]
    print(f"# scan_repo: {len(hits)} leads in {os.path.abspath(a.path)}\n")
    print("| rule | severity | code | tests | docs |\n|---|---|---|---|---|")
    for r in order:
        if by.get(r):
            def n(w):
                return sum(h["where"] == w for h in by[r])
            print(f"| {r} | {top_sev(by[r])} | {n('code')} | {n('test')} | {n('doc')} |")
    for r in order:
        rows = by.get(r)
        if not rows:
            continue
        print(f"\n## {r} ({top_sev(rows)})")
        rank = {"code": 0, "test": 1, "doc": 2}
        rows = sorted(rows, key=lambda h: (rank[h["where"]], h["file"], h["line"]))
        for h in rows[: a.max_per_rule]:
            tag = "" if h["where"] == "code" else f" [{h['where']}]"
            print(f"- {h['file']}:{h['line']}{tag}  {h['text']}")
        if len(rows) > a.max_per_rule:
            print(f"- … {len(rows) - a.max_per_rule} more (use --json or --only {r})")


if __name__ == "__main__":
    sys.exit(main())
