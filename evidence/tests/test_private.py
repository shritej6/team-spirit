"""Secrets in a package are found. What real runs say is not taken for a secret."""
import unittest

from evidence.checks import check
from evidence.private import found_in

from .plant import Planted, changed

# Made up for this test, and put together here so that no scanner takes them for real.
SECRETS = {
    "a private key": "-----BEGIN " + "PRIVATE KEY-----", "an API key": "sk-" + "ant-api03-abcdefghij",
    "a GitHub token": "gh" + "p_" + "a1" * 18, "a password": "password = hunter2", "a token": '"token": "x1"',
    "an address": "connect to 203.0.113.7:443 failed", "an IPv6 address": "peer fe80::1ff:fe23:4567:890a",
    "a network card": "52:54:00:12:34:56", "a machine": "mch_20025fda31a3faad6b66", "a point": "pnt_f95fbfaf49b365ed368a",
    "an organisation": "org-" + "0123abcd", "a page": "https://internal.example/x", "mail": "someone@example.com",
    "memory": "at 0x7ffc12345678", "a memory dump": "7f454c4602010100000000000000000003003e00", "raw bytes": "\x7fELF\x02\x01",
}


class Private(Planted):
    def test_each_planted_secret_stops_the_package(self):
        lines = self.lines()
        for what, secret in SECRETS.items():
            with self.subTest(what):
                self.fresh()
                self.put(lines[:5] + [changed(lines[5], note=f"{lines[5]} {secret}")] + lines[6:], hide=True)
                found = check(self.folder).checks["private"]
                self.assertEqual(found["state"], "failed")
                self.assertIn("records.jsonl, line 6", found["why"])
                self.assertNotIn(secret, found["why"])

    def test_a_secret_cannot_hide_behind_an_escape(self):
        lines = self.lines()
        hidden = lines[5].replace("nobody", "mch\\u005f20025fda31a3faad6b66")
        self.assertNotIn("mch_", hidden)
        self.put(lines[:5] + [hidden] + lines[6:], hide=True)
        self.assertEqual(check(self.folder).checks["private"]["state"], "failed")

    def test_the_manifest_is_looked_at_too(self):
        self.manifest(lambda manifest: manifest["run"].update(where="server 203.0.113.7"))
        self.assertIn("manifest.json", check(self.folder).checks["private"]["why"])


class Harmless(unittest.TestCase):
    def test_what_programs_really_say(self):
        for text in ('the upgrade cannot be run again: {"error": "no process 25"}', "OpenSSL 3.0.13, nginx 1.24",
                     "write /var/lib/qshield/master-/1/agent.so", "127.0.0.1:443 and ::1", "root:0.1.1.0", "at 12:30:45",
                     "3,17,42", "X25519MLKEM768", "1234567890" * 20 + "/" + "9" * 300, "customer 2 charged twice"):
            self.assertEqual(found_in(text), [], text)
