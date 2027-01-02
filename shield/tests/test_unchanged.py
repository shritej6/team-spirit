"""The plan was tried on a copy of the server, so it may go only to the server as it was
copied. What changes it, what does not, and a change at the last moment."""
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import linux  # noqa: E402
import rehearse  # noqa: E402
import test_rehearsal  # noqa: E402
from bench import Nginx, wait_for  # noqa: E402
from nginx import Refused  # noqa: E402
from probe import CLASSIC, NEW, chosen  # noqa: E402

GOOD = test_rehearsal.GOOD
# An invented look at a server: each part has two entries.
LOOK = {part: {"one": "a", "two": "b"} for part in rehearse.PARTS}


class Words(unittest.TestCase):
    """Runs anywhere."""

    def test_each_part_is_compared_and_named(self):
        self.assertEqual(rehearse.changes(LOOK, LOOK), [])
        for part in rehearse.PARTS:
            for now in ({"one": "a", "two": "c"}, {"one": "a"}):
                self.assertEqual(rehearse.changes(LOOK, {**LOOK, part: now}), [f"{part} (two)"])
            self.assertEqual(rehearse.changes(LOOK, {**LOOK, part: {**LOOK[part], "new": "a"}}), [f"{part} (new)"])

    def test_what_the_upgrade_changes_is_left_out_only_after_it(self):
        ours = {**LOOK, "code of the workers": {**LOOK["code of the workers"], f"{rehearse.HOME}/7-1/1/agent.so": "x"},
                "answers": {"one": "new"}}
        self.assertEqual(rehearse.changes(LOOK, ours, upgraded=True), [])
        self.assertEqual(len(rehearse.changes(LOOK, ours)), 2)

    def carry_out(self, replies):
        """What the machine is asked, and the report, when it gives these replies."""
        asked = []

        class Live:
            def run(self, *words, **_):
                asked.append(words[3])
                return SimpleNamespace(stdout=replies[words[3]], stderr="planted")

        with mock.patch.object(rehearse, "rehearse", lambda *_: ({}, [])):
            return asked, rehearse.carry_out(Live(), json.dumps(GOOD))

    def test_a_look_that_is_not_whole_stops_it_before_the_copy(self):
        whole = {**LOOK, "main process": {"pid": "7"}}
        for reply, reason in (("", "gave no answer"), ('{"state": "new"}', "not whole"), ('{"error": "why"}', "why"),
                              (json.dumps({**whole, "more": 1}), "not whole")):
            asked, report = self.carry_out({"look": reply})
            self.assertEqual((asked, report["rehearsed"], report["applied"]), (["look"], False, False))
            self.assertIn(reason, report["refused"][0])

    def test_a_changed_server_is_named_and_silence_is_not_taken_for_a_refusal(self):
        before = {**LOOK, "main process": {"pid": "7"}}
        for reply, reason in ((json.dumps({"changed": {**before, "main process": {"pid": "8"}}}), "main process (pid)"),
                              ("", "not known whether the server was upgraded")):
            asked, report = self.carry_out({"look": json.dumps(before), "apply": reply})
            self.assertEqual((asked, report["applied"]), (["look", "apply"], False))
            self.assertIn(reason, report["refused"][0])

    def test_finds_every_file_of_a_configuration(self):
        with tempfile.TemporaryDirectory() as folder:
            home = Path(folder)
            (home / "more").mkdir()
            (home / "main").write_text("# include no/*;\nhttp { include 'more/*.conf'; ssl_dhparam gone; }")
            (home / "more/a.conf").write_text(f"include {home}/main; server{{ssl_certificate a.crt;\n"
                                              "  ssl_certificate_key\t$name.key; proxy_ssl_trusted_certificate b.crt;}")
            (home / "a.crt").write_text("x")
            found = rehearse._configuration(str(home / "main"))
            self.assertEqual({str(Path(name).relative_to(home)) for name in found},
                             {"main", "more/a.conf", "a.crt", "b.crt", "$name.key", "gone"})
            self.assertEqual(found[f"{home}/gone"], rehearse.MISSING)
            with self.assertRaisesRegex(Refused, "is not there"):
                rehearse._configuration(str(home / "none"))


@linux.only
class OnNginx(unittest.TestCase):
    def nginx(self, **settings):
        self.server = Nginx(**settings)
        self.addCleanup(self.server.close)

    def carry_out(self, meanwhile):
        stand = test_rehearsal.Stand(self.server, meanwhile)
        return rehearse.carry_out(stand, json.dumps(GOOD), pid_file=str(self.server.home / "pid"))

    def group(self):
        return {chosen(("127.0.0.1", self.server.port)) for _ in range(8)}

    def refused(self, meanwhile, *reasons, group="X25519"):
        """With this change during the rehearsal, the plan must be refused for these reasons."""
        report = self.carry_out(meanwhile)
        self.assertEqual((report["rehearsed"], report["applied"]), (True, False), report)
        for reason in ("not as it was when it was copied", *reasons):
            self.assertIn(reason, report["refused"][0])
        self.assertEqual(self.group(), {group})
        if group != NEW:
            self.assertNotIn("agent.so", Path(f"/proc/{self.server.pid}/maps").read_text())

    def applied(self, meanwhile):
        """With this event during the rehearsal, the plan must still be applied."""
        report = self.carry_out(meanwhile)
        self.assertTrue(report["applied"], report)
        self.assertEqual(self.group(), {NEW})

    def reload(self):
        """Makes nginx read its configuration again, and waits for the new workers."""
        old = set(self.server.workers())
        self.server.signal("HUP")
        wait_for(lambda: self.server.workers() and not old & set(self.server.workers()))

    def restart(self):
        self.server.end()
        self.server.start()

    def test_another_main_process(self):
        self.nginx()
        self.refused(self.restart, "main process (pid, start)")

    def test_a_changed_configuration_loaded_or_not(self):
        self.nginx(extra="include more/*.conf;")
        (self.server.home / "more").mkdir()
        more, certificate = self.server.home / "more/new.conf", self.server.home / "a.crt"
        self.refused(lambda: more.write_text("server_tokens off;\n"), f"configuration ({more})")
        self.refused(lambda: (more.write_text("server_tokens on;\n"), self.reload()), f"configuration ({more})")
        self.refused(lambda: certificate.write_text(certificate.read_text() + "\n"), f"configuration ({certificate})")

    def test_a_reload_that_loads_an_older_change(self):
        """The files are the same before and after, so only the answers tell."""
        self.nginx(extra="include mor[e];")
        (self.server.home / "more").write_text("ssl_ecdh_curve X25519:P-256;\n")
        self.refused(self.reload, f"answers (127.0.0.1:{self.server.port})")

    def test_a_library_that_was_updated(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        os.chmod(folder.name, 0o755)
        library = Path(folder.name) / "libz.so.1"
        shutil.copy("/lib/x86_64-linux-gnu/libz.so.1", library)
        self.nginx(env={"LD_LIBRARY_PATH": folder.name})
        self.assertIn(str(library), Path(f"/proc/{self.server.pid}/maps").read_text())

        def update():
            new = library.with_suffix(".new")
            new.write_bytes(library.read_bytes() + b"newer")
            new.replace(library)
        self.refused(update, f"code of the main process ({library})", f"code of the workers ({library})")

    def test_somebody_else_upgraded_it(self):
        self.nginx()
        self.refused(lambda: self.server.shield("apply"), "state of the shield", "answers", group=NEW)

    def test_workers_that_come_and_go_are_no_change(self):
        for what in (self.reload, lambda: os.kill(self.server.workers()[0], 9),
                     lambda: os.utime(self.server.config), lambda: None):
            self.nginx()
            self.applied(what)

    def at_the_last_moment(self, change):
        """`change` comes when the upgrade is done and nobody has looked again yet."""
        pid_file, plain = str(self.server.home / "pid"), rehearse.shield.apply
        now = rehearse.look(pid_file)

        def apply(*words):
            reply = plain(*words)
            self.assertEqual(self.group(), {NEW})
            change()
            return reply
        with mock.patch.object(rehearse.shield, "apply", apply):
            return rehearse.apply_if_same(pid_file, GOOD["groups"],
                                          {part: rehearse._mark(now[part]) for part in rehearse.PARTS})

    def test_a_change_during_the_upgrade_is_undone(self):
        self.nginx()
        with self.assertRaisesRegex(Refused, r"was switched back: configuration"):
            self.at_the_last_moment(lambda: self.server.config.write_text(self.server.config.read_text() + "\n"))
        self.assertEqual(self.group(), {"X25519"})

    def test_a_restart_during_the_upgrade_is_said(self):
        self.nginx()
        with self.assertRaisesRegex(Refused, "changed during the upgrade.*main process"):
            self.at_the_last_moment(self.restart)
        self.assertEqual(self.group(), {"X25519"})

    def test_a_reload_during_the_upgrade_is_no_change(self):
        self.nginx()
        self.assertEqual(self.at_the_last_moment(self.reload)["state"], "new")
        self.assertEqual(self.group(), {NEW})

    def test_it_finds_the_configuration_of_a_server_that_was_started_plainly(self):
        """As Ubuntu starts it, without -c: from how nginx was built."""
        self.nginx()
        with mock.patch.object(rehearse.Path, "read_bytes",
                               lambda path: b"nginx: master process /usr/sbin/nginx -g daemon on;\0"
                               if path.name == "cmdline" else Path("/usr/sbin/nginx").open("rb").read()):
            self.assertEqual(rehearse._main_file(self.server.pid), "/etc/nginx/nginx.conf")
        self.assertEqual(rehearse._main_file(self.server.pid), str(self.server.config))
        self.assertEqual(rehearse.look(str(self.server.home / "pid"))["answers"],
                         {f"127.0.0.1:{self.server.port}": list(CLASSIC)})


if __name__ == "__main__":
    unittest.main()
