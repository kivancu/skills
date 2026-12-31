# Measurement recipes

Every recipe below measures behavior: what a handshake actually negotiated, or whether a server actually refused something. Reading config only tells you what someone intended. Record a sanitized command and only the result fields needed for the report.

Probe only hosts the project owns or operates. Use an external reference endpoint only when the requested scope permits it. In offline mode skip all network commands.

## Contents
1. Inbound TLS (`tls_probe.py`)
2. Outbound TLS per runtime
3. Images and bundled libraries
4. Datastores and brokers
5. SSH
6. Cloud load-balancer and CDN policies
7. When you cannot measure

## 1. Inbound TLS

```bash
python3 scripts/tls_probe.py api.example.com app.example.com:8443
python3 scripts/tls_probe.py --file hosts.txt --json > tls.json
```

The probe needs an `openssl` CLI ≥ 3.5. On macOS, run `brew install openssl@3` and then `OPENSSL=$(brew --prefix openssl@3)/bin/openssl python3 scripts/tls_probe.py …`, or use the Docker line the script prints.

**Reading the table:**

| Column | Meaning |
|---|---|
| `negotiated group` | The group the server picked when offered OpenSSL's defaults (hybrid first). `X25519MLKEM768` means it works today. `X25519`, `secp256r1` and similar mean classical. TLS 1.2 shows the ephemeral key type instead. |
| `hybrid PQ observed` | Yes if either handshake negotiated the hybrid group. A negative describes the observed offer on this connection only. |
| `hybrid-only offer` | Result of offering only the hybrid group. Timeouts, transport failures and missing negotiated groups stay unknown. Report the reason. |
| `chain` | Key type of each certificate as served, leaf first. When Python ≥ 3.13 can build the verified chain, the trust-store root is appended and marked `[trust store]`. |

**Flags:**
- `ca-key-ec-p256`: verify the trust root against [the current policy](timeline.md). A locally trusted private PKI is outside this Chrome change.
- `no-hybrid-pq` means a classical connection succeeded and the second offer met an explicit rejection. Confirm the cause before generalizing.
- `hybrid-unmeasured` means insufficient evidence. `inconsistent-handshakes` preserves a positive observation despite a subsequent rejection.
- `not-tls1.3`
- `chain-does-not-verify`
- `rsa-under-2048`
- `leaf-expires-<30d`
- `no-dns`
- `no-handshake`

To see the same thing by hand:

```bash
echo | openssl s_client -connect HOST:443 -servername HOST 2>&1 | grep -E 'Negotiated TLS1.3 group|Peer Temp Key|Protocol'
echo | openssl s_client -connect HOST:443 -servername HOST -showcerts 2>/dev/null \
  | openssl crl2pkcs7 -nocrl -certfile /dev/stdin | openssl pkcs7 -print_certs -text -noout \
  | grep -E 'Subject:|NIST CURVE|Public-Key|CA:(TRUE|FALSE)'
```

## 2. Outbound TLS per runtime

Run checks inside the authorized application image. Use an approved project host with known hybrid support. A classical negotiation describes this connection only. If group reporting is unavailable, mark it unmeasured.

**Python:**
```bash
docker run --rm -v "$PWD/scripts:/s:ro" --entrypoint python3 IMAGE -I /s/outbound_kex.py --host HOST
```

The following Cloudflare recipes and the optional Python `--cloudflare-trace` mode require explicit permission for a public reference check. Skip them for project-only or offline work. Record the reference host separately from the project's actual endpoints.

**Node.js:**
```bash
docker run --rm --entrypoint node IMAGE -e "fetch('https://www.cloudflare.com/cdn-cgi/trace').then(r=>r.text()).then(t=>console.log('openssl', process.versions.openssl, (t.match(/^kex=.*$/m)||['kex=?'])[0]))"
```

**Go.** Build this inside the module that ships, with its Go version and its `tls.Config` if it customizes one:
```go
package main

import ("fmt"; "io"; "net/http")

func main() {
	r, err := http.Get("https://www.cloudflare.com/cdn-cgi/trace")
	if err != nil { panic(err) }
	b, _ := io.ReadAll(r.Body)
	fmt.Print(string(b))
}
```

**Java.** This needs a JDK image with `jshell`. On a JRE-only image, add the same three lines to a test class.
```bash
echo 'System.out.println(java.net.http.HttpClient.newHttpClient().send(java.net.http.HttpRequest.newBuilder(java.net.URI.create("https://www.cloudflare.com/cdn-cgi/trace")).build(), java.net.http.HttpResponse.BodyHandlers.ofString()).body())' | docker run --rm -i --entrypoint jshell IMAGE -q -
```

**curl, Ruby and PHP** link a system or bundled library:
```bash
curl -V | head -1; curl -sS https://www.cloudflare.com/cdn-cgi/trace | grep -E '^(tls|kex)='
ruby -ropenssl -e 'puts OpenSSL::OPENSSL_LIBRARY_VERSION'
php -r 'echo OPENSSL_VERSION_TEXT, PHP_EOL;'
```

The `kex=` field is not a documented Cloudflare interface; treat it as best effort. On Python 3.15+, `outbound_kex.py` uses the documented `SSLSocket.group()` instead.

Exec'ing into a **running** production pod (`kubectl exec`) counts as production access, so ask first. Running the same image locally is usually just as good.

## 3. Images and bundled libraries

```bash
docker run --rm --entrypoint sh IMAGE -c 'head -2 /etc/os-release; openssl version 2>/dev/null || true'
# libssl copies shipped inside wheels or apps: these, not the system one, do the handshake for that client
docker run --rm --entrypoint sh IMAGE -c 'find / -xdev \( -name "libssl*.so*" -o -name "libcrypto*.so*" \) 2>/dev/null | grep -v "^/usr/lib\|^/lib"'
```

**No Docker daemon?** Read the base image from the Dockerfile and look up its OpenSSL in `runtimes.md`. Mark the result as "derived from base image, not measured".

## 4. Datastores and brokers

**PostgreSQL** (also covers pgbouncer and RDS/Aurora):
```bash
python3 scripts/tls_probe.py --starttls postgres db.example.com:5432      # TLS, chain, hybrid PQ accepted?
```
```sql
SELECT ssl, version, cipher FROM pg_stat_ssl WHERE pid = pg_backend_pid();  -- this session's TLS
```
- **Enforcement test.** Connect with `psql "host=H dbname=D user=U sslmode=disable" -c 'select 1'`. A refusal mentioning "no encryption" or `pg_hba.conf` proves the server enforces TLS. Use read-only credentials and ask first if this is production.
- **Through a pooler.** Connecting through it and reading `pg_stat_ssl` shows the **pooler→database** leg, because the backend belongs to the pooler.
- **Groups.** PostgreSQL cannot report the negotiated group. Use the probe's "hybrid PQ accepted" column, and read `ssl_groups` (PostgreSQL 18; older versions use `ssl_ecdh_curve`).

**MySQL/MariaDB:**
- `tls_probe.py --starttls mysql host:3306`
- `SHOW SESSION STATUS LIKE 'Ssl_version';`
- `SHOW VARIABLES LIKE 'require_secure_transport';`

**Redis/Valkey:**
- Use `tls_probe.py host:6380` for a TLS port; the probe speaks TLS directly, with no STARTTLS.
- A plaintext port that answers `redis-cli -h host -p 6379 PING` proves plaintext is open. Run it only from where the application runs.

**Kafka, MongoDB, ClickHouse, AMQP, NATS** listen on TLS directly:
```bash
python3 scripts/tls_probe.py broker:9093 mongo:27017 clickhouse:8443 clickhouse:9440 rabbit:5671
```
Also read the client config (`security.protocol`, `tls=true`, `secure=True`).

**SMTP/IMAP/LDAP:** `tls_probe.py --starttls smtp host:587` (also `imap`, `ldap`).

## 5. SSH

```bash
ssh -Q kex | grep -E 'mlkem|sntrup'                                  # what this client can offer
ssh -o BatchMode=yes -v HOST exit 2>&1 | grep -E 'kex: algorithm|remote software version'
```
- `mlkem768x25519-sha256` or `sntrup761x25519-sha512` means PQ key exchange.
- On servers you administer, `sshd -T | grep -i kexalgorithms` shows the effective list.

## 6. Cloud load-balancer and CDN policies (read-only API calls)

```bash
aws elbv2 describe-listeners --load-balancer-arn ARN --query 'Listeners[].[Port,Protocol,SslPolicy]' --output table
gcloud compute ssl-policies list --format='table(name,profile,minTlsVersion)'
grep -rn 'ssl_policy\|SslPolicy\|sslPolicy' --include='*.tf' --include='*.yaml' --include='*.json' --include='*.ts' .
```
- An AWS listener policy without `-PQ-` in its name does not offer hybrid PQ. Infrastructure-as-code that omits the policy gets the non-PQ default.
- Confirm a policy change from the outside with `tls_probe.py`: a configured policy only shows what someone intended, while the probe shows what the listener actually negotiates.

## 7. When you cannot measure

Say exactly what blocked you (no DNS, no network path, no credentials, no Docker daemon, no prod access) and what would settle it. Before you give up, look for a direct behavioral test. A refused plaintext connection, an error message or a version banner often answers the question without the access you lack.
