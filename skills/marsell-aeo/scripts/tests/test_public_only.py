"""--public-only: a check run on a server for strangers opens public internet addresses and nothing else.

Nothing here leaves this computer. Where a test needs "the public internet", the two functions the mode reaches the
network through are replaced: names answer with the addresses the test gives them, and a connection to a public
address lands on a stand-in site served here.
"""

import contextlib
import io
import os
import socket
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import demo_site  # noqa: E402
from marsell_aeo import cli, net, sitecheck  # noqa: E402

PUBLIC = "93.184.216.34"
PUBLIC_TOO = "93.184.216.35"
PRIVATE = "10.0.0.5"


def run(*argv: str) -> tuple:
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = cli.main(list(argv))
    return code, out.getvalue(), err.getvalue()


class Hops(BaseHTTPRequestHandler):
    """A site whose pages send the reader on: each path in `server.moves` answers 302 to where it points."""

    def log_message(self, format: str, *args) -> None:  # quiet
        del format, args

    def do_GET(self) -> None:
        self.server.seen.append((self.headers.get("Host"), self.path))  # type: ignore[attr-defined]
        target = self.server.moves.get(self.path)  # type: ignore[attr-defined]
        body = b"" if target else b"<html><head><title>Here</title></head><body><h1>Here</h1></body></html>"
        self.send_response(302 if target else 200)
        if target:
            self.send_header("Location", target)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def hops(moves: dict) -> ThreadingHTTPServer:
    server = ThreadingHTTPServer(("127.0.0.1", 0), Hops)
    server.moves, server.seen = moves, []  # type: ignore[attr-defined]
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


class PublicOnly(unittest.TestCase):
    def setUp(self) -> None:
        net.public_only()
        self.addCleanup(net.public_only, False)

    def internet(self, names: dict, server: ThreadingHTTPServer) -> list:
        """Names answer with the addresses given, and a connection to any address lands on `server`. Returns the list
        of addresses connections were made to, as (address, port)."""
        dialled: list = []

        def resolve(host: str, port: int) -> list:
            del port
            if host in names:
                return list(names[host])
            try:  # an address written as numbers answers with itself, as it does for a real resolver
                return [str(net.ipaddress.ip_address(host))]
            except ValueError:
                raise socket.gaierror(f"{host} does not resolve") from None

        def connect(address: str, port: int, timeout, source_address=None):
            del source_address
            dialled.append((address, port))
            return socket.create_connection(("127.0.0.1", server.server_address[1]), timeout)

        for name, stand_in in (("_resolve", resolve), ("_connect", connect)):
            patch = mock.patch.object(net, name, stand_in)
            patch.start()
            self.addCleanup(patch.stop)
        return dialled

    def stop(self, server: ThreadingHTTPServer) -> None:
        server.shutdown()
        server.server_close()


class Addresses(unittest.TestCase):
    def test_what_is_not_the_public_internet(self) -> None:
        for address in (
            "127.0.0.1", "127.8.8.8", "0.0.0.0", "10.0.0.5", "172.16.4.1", "192.168.1.1",  # this computer, private networks
            "169.254.169.254",  # link-local, where cloud hosts keep their metadata
            "100.64.0.1",  # a carrier's shared range
            "224.0.0.1", "255.255.255.255", "240.0.0.1", "192.0.2.1", "198.51.100.7", "203.0.113.9", "198.18.0.1",
            "::1", "::", "fe80::1", "fe80::1%eth0", "fc00::1", "fd12:3456::1", "fec0::1", "ff02::1", "2001:db8::1",
            "::ffff:127.0.0.1", "::ffff:10.0.0.5", "::ffff:169.254.169.254",  # an IPv4 address written as IPv6
            "2002:7f00:1::", "2002:a00:5::",  # 6to4 around 127.0.0.1 and 10.0.0.5
            "64:ff9b::7f00:1", "64:ff9b::a00:5",  # the translator's range around the same two
            "2001:0:4136:e378:8000:63bf:3fff:fdd2",  # Teredo
            "::127.0.0.1", "not an address", "",
        ):
            self.assertFalse(net.is_public_address(address), address)

    def test_what_is(self) -> None:
        for address in ("93.184.216.34", "1.1.1.1", "8.8.8.8", "2606:4700:4700::1111", "2a00:1450:4001:81b::200e", "::ffff:93.184.216.34", "64:ff9b::5db8:d822"):
            self.assertTrue(net.is_public_address(address), address)


class Refusals(PublicOnly):
    def test_a_site_on_this_computer_is_refused_before_anything_is_sent(self) -> None:
        site = demo_site.start(site=demo_site.HARBOR)
        self.addCleanup(self.stop, site)
        address = f"http://127.0.0.1:{site.server_address[1]}"
        self.assertIn("not checked here", net.refusal(address) or "")
        got = net.fetch(address + "/")
        self.assertEqual(got.status, 0)
        self.assertIn("refused", got.error or "")

    def test_what_is_refused_and_why(self) -> None:
        server = hops({})
        self.addCleanup(self.stop, server)
        self.internet({"outside.example": [PUBLIC], "inside.example": [PRIVATE], "both.example": [PUBLIC, PRIVATE], "six.example": ["::1"]}, server)
        self.assertIsNone(net.refusal("outside.example"))
        self.assertIsNone(net.refusal("https://outside.example/pricing"))
        self.assertIsNone(net.refusal("http://outside.example:80/"))
        self.assertIsNone(net.refusal("nowhere.example"), "a name that does not resolve is the check's to report")
        for target, words in (
            ("inside.example", "not an address on the public internet"),
            ("both.example", "not an address on the public internet"),  # one private answer among public ones
            ("six.example", "not an address on the public internet"),
            ("https://outside.example:8443", "port 8443"),
            ("http://outside.example:22", "port 22"),
            ("https://someone:secret@outside.example", "user name or a password"),
            ("ftp://outside.example/file", "not a web address"),
            ("file:///etc/passwd", "not a web address"),
            ("https://", "not a web address"),
        ):
            self.assertIn(words, net.refusal(target) or "", target)

    def test_other_ways_to_write_this_computer(self) -> None:
        # What the resolver answers is what is checked, however the address was written. These four are read by this
        # computer's own resolver with no question sent to a name server.
        for target in ("http://localhost/", "http://127.0.0.1/", "http://[::1]/", "http://[::ffff:7f00:1]/"):
            try:
                answers = net._resolve(net.urllib.parse.urlsplit(target).hostname or "", 80)
            except OSError:
                continue  # this computer has no such address at all (no IPv6), so nothing is opened either
            self.assertTrue(answers and not any(net.is_public_address(a) for a in answers), target)
            self.assertIn("not checked here", net.refusal(target) or "", target)

    def test_numbers_a_resolver_reads_as_this_computer(self) -> None:
        # 2130706433 and 0x7f000001 are 127.0.0.1 to many resolvers. Whatever they answer is what gets checked.
        server = hops({})
        self.addCleanup(self.stop, server)
        dialled = self.internet({"2130706433": ["127.0.0.1"], "0x7f000001": ["127.0.0.1"], "127.1": ["127.0.0.1"]}, server)
        for target in ("http://2130706433/", "http://0x7f000001/", "http://127.1/"):
            self.assertIn("not checked here", net.refusal(target) or "", target)
            self.assertIn("refused", net.fetch(target).error or "", target)
        self.assertEqual(dialled, [])


class Requests(PublicOnly):
    def test_a_public_site_is_read_by_the_address_that_was_checked(self) -> None:
        server = hops({"/old": "http://other.example/new"})
        self.addCleanup(self.stop, server)
        dialled = self.internet({"outside.example": [PUBLIC], "other.example": [PUBLIC_TOO]}, server)
        got = net.fetch("http://outside.example/old")
        self.assertEqual(got.status, 200)
        self.assertEqual(got.final_url, "http://other.example/new")
        self.assertIn("<h1>Here</h1>", got.body)
        self.assertEqual(dialled, [(PUBLIC, 80), (PUBLIC_TOO, 80)])
        self.assertEqual(server.seen, [("outside.example", "/old"), ("other.example", "/new")])

    def test_a_redirect_to_a_private_address_is_not_followed(self) -> None:
        server = hops({"/go": "http://inside.example/secret", "/meta": "http://169.254.169.254/latest/meta-data/", "/port": "http://outside.example:8080/admin"})
        self.addCleanup(self.stop, server)
        dialled = self.internet({"outside.example": [PUBLIC], "inside.example": [PRIVATE]}, server)
        for path in ("/go", "/meta", "/port"):
            got = net.fetch(f"http://outside.example{path}")
            self.assertNotEqual(got.status, 200, path)
            self.assertIn("refused", got.error or "", path)
            self.assertEqual(got.body, "", path)
        self.assertEqual(dialled, [(PUBLIC, 80)] * 3)
        self.assertEqual([path for _, path in server.seen], ["/go", "/meta", "/port"])

    def test_a_redirect_out_of_the_web_is_not_followed(self) -> None:
        own = Path(__file__).resolve().as_uri()
        server = hops({"/file": own, "/ftp": "ftp://outside.example/file", "/data": "data:text/plain,hello"})
        self.addCleanup(self.stop, server)
        dialled = self.internet({"outside.example": [PUBLIC]}, server)
        for path in ("/file", "/ftp", "/data"):
            got = net.fetch(f"http://outside.example{path}")
            self.assertNotEqual(got.status, 200, path)
            self.assertTrue(got.error, path)
            self.assertNotIn("public-only", got.body, path)  # this file's own first line: it was not read
        self.assertEqual(dialled, [(PUBLIC, 80)] * 3)

    def test_where_a_link_points_is_asked_the_same_way(self) -> None:
        server = hops({"/go": "http://inside.example/secret"})
        self.addCleanup(self.stop, server)
        dialled = self.internet({"outside.example": [PUBLIC], "inside.example": [PRIVATE]}, server)
        self.assertEqual(net.next_hop("http://outside.example/go"), "http://inside.example/secret")
        self.assertIsNone(net.next_hop("http://inside.example/secret"))
        self.assertEqual(dialled, [(PUBLIC, 80)])

    def test_a_proxy_named_in_the_environment_is_not_used(self) -> None:
        server = hops({})
        self.addCleanup(self.stop, server)
        dialled = self.internet({"outside.example": [PUBLIC]}, server)
        with mock.patch.dict(os.environ, {"http_proxy": "http://127.0.0.1:9", "HTTP_PROXY": "http://127.0.0.1:9"}):
            got = net.fetch("http://outside.example/")
        self.assertEqual(got.status, 200)
        self.assertEqual(dialled, [(PUBLIC, 80)])

    def test_a_whole_check_runs_as_it_does_without_the_mode(self) -> None:
        site = demo_site.start(site=demo_site.NORTHSIDE)
        self.addCleanup(self.stop, site)
        net.public_only(False)
        direct = sitecheck.audit_site(f"http://127.0.0.1:{site.server_address[1]}", archetype="dtc", timeout=5)
        net.public_only()
        dialled = self.internet({"northsidecoffee.example": [PUBLIC]}, site)
        guarded = sitecheck.audit_site("http://northsidecoffee.example", archetype="dtc", timeout=5)
        ids = lambda report: sorted((f["code"], f["severity"]) for f in report["findings"])  # noqa: E731
        self.assertEqual(ids(guarded), ids(direct))
        self.assertTrue(ids(guarded))
        self.assertEqual(set(dialled), {(PUBLIC, 80)})


class CommandLine(unittest.TestCase):
    def setUp(self) -> None:
        self.addCleanup(net.public_only, False)
        self.site = demo_site.start(site=demo_site.HARBOR)
        self.addCleanup(self.site.server_close)
        self.addCleanup(self.site.shutdown)
        self.address = f"http://127.0.0.1:{self.site.server_address[1]}"

    def test_the_mode_is_off_unless_asked_for(self) -> None:
        code, out, _ = run("check", self.address, "--archetype", "dtc", "--format", "md", "--timeout", "5")
        self.assertEqual(code, 0)
        self.assertIn("AI engines can reach and read this site", out)
        self.assertFalse(net.is_public_only())

    def test_a_refused_site_exits_3_and_says_why(self) -> None:
        for argv in (("check", self.address, "--public-only"), ("check", "localhost", "--public-only"), ("llms", self.address, "--public-only"), ("compare", "localhost", self.address, "--public-only")):
            code, out, err = run(*argv)
            self.assertEqual(code, cli.REFUSED, argv)
            self.assertEqual(out, "", argv)
            self.assertIn("not checked here", err, argv)
            net.public_only(False)

    def test_the_environment_turns_it_on_too(self) -> None:
        with mock.patch.dict(os.environ, {"MARSELL_AEO_PUBLIC_ONLY": "1"}):
            code, _, err = run("check", self.address)
        self.assertEqual(code, cli.REFUSED)
        self.assertIn("not checked here", err)

    def test_no_file_is_read_as_a_saved_check(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            saved = str(Path(folder) / "saved.json")
            self.assertEqual(run("check", self.address, "--archetype", "dtc", "--json", saved, "-q", "--timeout", "5")[0], 0)
            code, out, err = run("check", saved, "--format", "md")
            self.assertEqual(code, 0)  # without the mode a saved check is read, as before
            self.assertIn("AI engines can reach and read this site", out)
            code, out, err = run("check", saved, "--format", "md", "--public-only")
            self.assertEqual(code, cli.REFUSED)
            self.assertEqual(out, "")
            self.assertIn("not a web address", err)


if __name__ == "__main__":
    unittest.main()
