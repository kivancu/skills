"""Only offline inputs. Real DNS, TLS and secrets have no role in these tests."""

import json
import runpy
import shutil
import sys
from unittest.mock import Mock, patch

from support import Sandbox


class Pqc(Sandbox):
    name = "pqc-audit"
    script = "scripts/scan_repo.py"

    def test_diagnostics_never_echo_source(self):
        marker = "CANARY9876543210Sensitive"
        self.write(
            "http.py",
            f'get(url, headers={{"Authorization":"Bearer {marker}"}}, verify=False)\n',
        )
        self.write(".env.example", "PAYMENT_SECRET=" + marker + "\n")
        for args in [(), ("--json",)]:
            result = self.cli(self.repo, *args)
            self.assertNotIn(marker, result.stdout + result.stderr)
            self.assertNotIn("headers", result.stdout)
            self.assertIn("PAYMENT_SECRET", result.stdout)
            self.assertIn("tls-verify-off", result.stdout)
            if args:
                self.assertEqual(
                    {(h["file"], h["line"]) for h in json.loads(result.stdout)},
                    {("http.py", 1), (".env.example", 1)},
                )

    def test_tracked_install_does_not_scan_itself_or_hide_project_sources(self):
        self.git("init", "-q")
        self.write("app.py", "print('hi')\n")
        self.write(".github/build.py", "request(verify=False)\n")
        self.write("tests/test_app.py", "request(verify=False)\n")
        self.commit("service")

        def scan(script):
            return json.loads(self.cli(self.repo, "--json", script=script).stdout)

        before = scan(self.script)
        self.assertEqual(len(before), 2)
        copied = self.repo / ".agents/skills/pqc-audit"
        shutil.copytree(self.install, copied)
        self.commit("share audit")
        self.assertEqual(scan(copied / self.script), before)
        self.assertEqual(scan(self.script), before)

    def test_outbound_host_never_falls_back_to_a_third_party(self):
        main = runpy.run_path(str(self.install / "scripts/outbound_kex.py"))["main"]
        ref = Mock(return_value="X25519MLKEM768")
        with (
            patch.dict(
                main.__globals__,
                {"via_group_api": Mock(return_value=None), "via_trace": ref},
            ),
            patch("builtins.print"),
        ):
            with patch.object(sys, "argv", ["audit", "--host", "owned.invalid"]):
                self.assertEqual(main(), 2)
                ref.assert_not_called()
            with patch.object(sys, "argv", ["audit", "--cloudflare-trace"]):
                self.assertEqual(main(), 0)
                ref.assert_called_once()

    def test_hybrid_measurement_preserves_observation_and_reason(self):
        ns = runpy.run_path(str(self.install / "scripts/tls_probe.py"))
        probe = ns["probe"]
        ok = "Protocol : TLSv1.3\nNegotiated TLS1.3 group: X25519MLKEM768\n"
        classic = ok.replace("X25519MLKEM768", "X25519")
        refused = "alert handshake failure\n"
        for first, other, accepted, state in (
            (ok, ok, True, "accepted"),
            (ok, "__TIMEOUT__", True, "unknown"),
            (
                ok.replace("X25519MLKEM768", "SecP256r1MLKEM768"),
                "__TIMEOUT__",
                True,
                "unknown",
            ),
            (ok.replace("X25519MLKEM768", "UNPARSED"), refused, None, "rejected"),
            (classic, "__TIMEOUT__", None, "unknown"),
            (classic, "Connection refused", None, "unknown"),
            (classic, refused, False, "rejected"),
            (ok, refused, True, "rejected"),
            (classic, ok + "Cipher is (NONE)\n", None, "unknown"),
            (classic, ok, True, "accepted"),
            (classic, "Protocol : TLSv1.3\n", None, "unknown"),
        ):
            with (
                self.subTest(first=first, other=other),
                patch.dict(
                    probe.__globals__,
                    {
                        "s_client": Mock(side_effect=[first, other]),
                        "socket": Mock(),
                        "verified_chain_pems": Mock(return_value=None),
                    },
                ),
            ):
                row = probe("unused", "offline.invalid", None, 1)
                self.assertIs(row["hybrid_pq"], accepted)
                self.assertEqual(row["hybrid_only"]["status"], state)
                self.assertEqual("no-hybrid-pq" in row["flags"], accepted is False)
                rendered = ns["to_markdown"]([row])
                if state == "unknown":
                    self.assertIn("unknown", rendered)
                    self.assertTrue(row["hybrid_only"]["reason"])
                    if other == "__TIMEOUT__":
                        self.assertIn("timeout", rendered)
