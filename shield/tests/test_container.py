"""From outside of a container: what the shield says of a process in it, and that
it finds dlopen in the libc of other systems. Runs as root on a computer with
Docker, with the container `box` of library.yml."""
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import linux  # noqa: E402
from bench import SHIELD  # noqa: E402
from probe import chosen  # noqa: E402
from test_library import NAMES  # noqa: E402

UNSEEN = "it does not see the files of the shield, as in a container"
NO_LIBC = "no libc.so.6 was found: glibc 2.34 or newer is needed"
# Runs in the container: starts an nginx, says where it is, and ends it after a line of input.
START = """import sys; sys.path.insert(0, "/repo/shield/tests")
from bench import Nginx
server = Nginx(); print(server.pid, server.port, flush=True); input(); server.close()"""
# Images of other systems, and the words with which the shield refuses a process in each.
OTHERS = {"debian:12": UNSEEN, "debian:13": UNSEEN, "ubuntu:22.04": UNSEEN, "ubuntu:26.04": UNSEEN,
          "fedora:43": UNSEEN, "debian:11": NO_LIBC, "alpine:3": NO_LIBC}


def output(*command):
    return subprocess.run(list(map(str, command)), check=True, capture_output=True, text=True).stdout


@linux.only
class Container(unittest.TestCase):
    def test_nginx_in_a_container_is_refused_and_goes_on(self):
        process = subprocess.Popen(["docker", "exec", "-i", "box", "python3", "-B", "-c", START],
                                   stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        self.addCleanup(process.communicate, "end\n")
        pid, port = map(int, process.stdout.readline().split())
        said = {}
        for command in ("status", "apply"):
            done = subprocess.run([sys.executable, "-B", SHIELD / "shield.py", command, "--pid", str(pid)],
                                  capture_output=True, text=True, check=False)
            said[command] = json.loads(done.stdout)
        self.assertEqual((said["status"].get("state"), said["status"].get("openssl")), ("old", "3.0.13"), said)
        self.assertIn(UNSEEN, said["apply"].get("error", ""), said)
        self.assertEqual({chosen(("127.0.0.1", port)) for _ in range(8)}, {"X25519"})


@linux.only
class OtherSystems(unittest.TestCase):
    def test_each_is_found_or_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            tool = Path(folder) / "other_libc"
            output("gcc", "-o", tool, Path(__file__).with_name("native") / "other_libc.c")
            for image, reason in OTHERS.items():
                with self.subTest(image):
                    self.one(tool, image, reason)

    def one(self, tool, image, reason):
        """Starts a container of this image, and tries to enter its `sleep`."""
        box = output("docker", "run", "-d", "--rm", "--init", image, "sleep", "600").strip()
        self.addCleanup(output, "docker", "rm", "-f", box)
        init = output("docker", "inspect", "-f", "{{.State.Pid}}", box).strip()
        pid = Path(f"/proc/{init}/task/{init}/children").read_text().split()[0]
        done = subprocess.run([SHIELD / "build/inject", pid, *(SHIELD / "build" / name for name in
                               ("agent.so", "inject", "oqsprovider.so"))], capture_output=True, text=True, check=False)
        self.assertEqual((done.returncode, done.stderr), (1, f"refused: {reason}\n"))
        if reason == UNSEEN:
            self.found_as_readelf_says(tool, pid, image)

    def found_as_readelf_says(self, tool, pid, image):
        """Our reader of libc and the program readelf must give the same addresses."""
        row = re.search(r"^(\w+)-(\w+) .*/libc\.so\.6$", Path(f"/proc/{pid}/maps").read_text(), re.M)
        file = f"/proc/{pid}/map_files/{row[1]}-{row[2]}"
        said = subprocess.run([tool, file, pid, row[1]], input=f"{len(Path(file).read_bytes())}\n",
                              check=True, capture_output=True, text=True).stdout
        table = output("readelf", "-W", "--dyn-syms", file)
        right = [int(re.search(rf"^\s*\d+: (\w+) .* {name}@@", table, re.M)[1], 16) + int(row[1], 16) for name in NAMES]
        self.assertEqual([int(word, 16) for word in said.split()[:3]], right, said)
        print(f"\n{image}: {re.search(r'dlopen@@(.*)', table)[1]}, found")


if __name__ == "__main__":
    unittest.main()
