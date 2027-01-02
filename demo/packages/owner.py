"""What the owner of the server does and sees after an update that was stopped:
look at dpkg's own report, start nginx again, repair with the commands that dpkg
and apt name, and run the update again. Facts only; judge.py gives the verdict.
Runs in the machine: guest.py uses it in a copy with memory.

usage: owner.py HOW     in a machine that started from a disk alone. HOW as in guest.py
"""
import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "power"))
import after  # noqa: E402
import inside  # noqa: E402
from inside import mission  # noqa: E402

NAMES = ("libc6", "libc-bin", "libssl3t64", "openssl", "nginx", "nginx-common", "nginx-light")
KEEP = "Dpkg::Options::=--force-confold"  # the owner's settings of nginx stay
MODULE = "libnginx-mod-stream"            # a part of nginx that the owner adds while it runs
UPDATE = ("apt-get", "install", "-y", "--only-upgrade", "--no-download", "-o", KEEP, *NAMES)
ADD = ("apt-get", "install", "-y", "--no-download", "-o", KEEP, MODULE)
REINSTALL = ("apt-get", "install", "-y", "--reinstall", "--no-download", "-o", KEEP)  # then names
CONFIGURE = ("dpkg", "--configure", "-a")
FIX = ("apt-get", "-f", "install", "-y", "--no-download", "-o", KEEP)
ADDRESS = ("127.0.0.1", 443)
SETTING = Path("/etc/dpkg/dpkg.cfg.d/docker-apt-speedup")
PLACES = ("/usr", "/etc", "/var/lib", "/var/cache")
KNOWN = Path("/opt/packages/known")       # the sum of each file, in the old and the new packages
PAPERS = ("usr/share/doc/", "usr/share/man/", "usr/share/lintian/")
LONG = 180                                # seconds for one command


def command(how):
    """What the owner asks apt for."""
    return ADD if how.startswith("module") else UPDATE


def run(*words):
    """A command as the owner types it: its exit code and its last words."""
    begun = time.monotonic()
    try:
        done = subprocess.run(words, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=LONG,
                              errors="replace", env={**os.environ, "DEBIAN_FRONTEND": "noninteractive", "LC_ALL": "C"})
        code, said = done.returncode, (done.stdout + done.stderr).strip()
    except subprocess.TimeoutExpired:
        code, said = None, f"no end in {LONG} s"
    except OSError as error:
        code, said = None, str(error)
    return {"command": " ".join(words[:3]), "code": code, "said": said[-700:], "seconds": round(time.monotonic() - begun, 1)}


def damaged():
    """Files of the seven packages that are not as the packages say. The container
    image has no manual pages, and the settings of nginx are the owner's."""
    said = subprocess.run(["dpkg", "--verify", *NAMES], capture_output=True, text=True, errors="replace")
    module = subprocess.run(["dpkg", "--verify", MODULE], capture_output=True, text=True, errors="replace")
    lines = [line for line in said.stdout.splitlines() + module.stdout.splitlines() if "/usr/share/" not in line and "/etc/nginx/nginx.conf" not in line]
    return lines[:20] + ([said.stderr.strip()[-200:]] if said.stderr.strip() else [])


def broken(known=KNOWN, root="/"):
    """Files whose words are of neither version: torn, or empty. A file that only one
    version has may be missing. Manuals and changelogs are not looked at: the container
    image leaves most of them out, and Ubuntu shortens some after it took their sums."""
    sums = {}
    for line in known.read_text().splitlines():
        told, name = line.split(maxsplit=1)
        sums.setdefault(name, []).append(told)
    found = []
    for name, told in sums.items():
        if name.startswith(PAPERS):
            continue
        try:
            words = Path(root, name).read_bytes()
        except OSError:
            if len(told) > 1:
                found.append(f"missing /{name}")
            continue
        if hashlib.md5(words).hexdigest() not in told:
            found.append(f"{'wrong' if words else 'empty'} /{name}")
    return found


def files():
    """{path: size} of each empty file, and of what dpkg had not finished with."""
    said = subprocess.run(["find", *PLACES, "-xdev", "-type", "f", "(", "-size", "0", "-o", "-name", "*.dpkg-new",
                           "-o", "-name", "*.dpkg-tmp", ")", "-printf", "%s %p\n"], capture_output=True, text=True)
    return {line.partition(" ")[2]: int(line.partition(" ")[0]) for line in said.stdout.splitlines()}


def packages():
    """What dpkg knows, and what is on the disk now."""
    said = subprocess.run(["dpkg-query", "-W", "-f", "${Package} ${Version} ${db:Status-Abbrev}\n", *NAMES, MODULE],
                          capture_output=True, text=True).stdout
    return {"audit": run("dpkg", "--audit"), "damaged": damaged(), "broken": broken(), "files": files(),
            "versions": dict(line.strip().split(" ", 1) for line in said.splitlines() if not line.strip().endswith(" un"))}


def server():
    """The nginx that runs now, or None."""
    try:
        found = mission.Server(int(inside.PID_FILE.read_text()))
        return found if len(found.processes()) > 1 and found.listening() else None
    except (OSError, ValueError, mission.Refused):
        return None


def new_customers():
    """How often each answer came, for some new customers at the same time."""
    return dict(mission.together(lambda _: mission.ask_new(ADDRESS, after.page_expected()), range(mission.NEW_CUSTOMERS)))


def running():
    """Whether nginx runs, and what new customers get. It may just be starting, so wait a little."""
    until = time.monotonic() + after.WAIT
    while server() is None and time.monotonic() < until:
        time.sleep(0.1)
    runs = server() is not None
    return {"runs": runs, "new": new_customers() if runs else {}}


def nginx_left():
    """Its processes that still live. One that ended and that nobody collected is no longer there."""
    said = subprocess.run(["pgrep", "-x", "nginx"], capture_output=True, text=True, check=False).stdout
    return [pid for pid in said.split() if mission.alive(pid)]


def start_again():
    """A plain stop and start of nginx, as at the next restart of the server. Raises
    SystemExit if a process of nginx does not end."""
    for name in ("TERM", "KILL"):
        subprocess.run(["pkill", f"-{name}", "-x", "nginx"], check=False)
        until = time.monotonic() + after.WAIT
        while (left := nginx_left()) and time.monotonic() < until:
            time.sleep(0.1)
    if left:
        raise SystemExit(f"nginx does not stop: {left}")
    inside.PID_FILE.unlink(missing_ok=True)
    started = run("/usr/sbin/nginx")
    return {**running(), "code": started["code"], "said": started["said"]}


def clean(there):
    """Whether dpkg reports nothing that is open."""
    return there["audit"]["code"] == 0 and not there["audit"]["said"]


def repair():
    """`dpkg --configure -a`, and apt's repair if something is still open."""
    done = [run(*CONFIGURE)]
    now = packages()
    if done[0]["code"] or not clean(now):
        done.append(run(*FIX))
        now = packages()
    return {"commands": done, **now, "start": start_again()}


def again(how):
    """The same command once more, to its end."""
    return {"command": run(*command(how)), **packages(), "start": start_again()}


def to_reinstall(there):
    """The packages that must be installed once more: dpkg marks them, or a file of theirs is broken."""
    found = [name for name, told in there["versions"].items() if told.endswith("R")]
    for line in there["broken"]:
        said = subprocess.run(["dpkg", "-S", line.partition(" ")[2]], capture_output=True, text=True, check=False).stdout
        found.append(said.partition(":")[0])
    return sorted({name for name in found if name})


def reinstall(there, how):
    """What dpkg advises when nothing else helped: each marked package by its name, then the update."""
    marked = to_reinstall(there)
    return {"marked": marked, "command": run(*REINSTALL, *marked), "update": run(*command(how)), **packages(), "start": start_again()}


def all_commands(how):
    """All that the owner does, one after the other, until nothing is open."""
    done = {"repaired": repair(), "again": again(how)}
    if to_reinstall(done["again"]):
        done["reinstalled"] = reinstall(done["again"], how)
    return done


def use_setting(how):
    """dpkg with the setting that Ubuntu's container image has."""
    if how.endswith("unsafe"):
        SETTING.write_bytes(Path("/opt/packages/container-setting").read_bytes())
        os.sync()


def after_start(how):
    """Everything of a machine that came up from a disk alone."""
    first = running()
    return {"boot": inside.boot_id(), "uptime": inside.uptime(), "journal": after.journal(),
            "memory_notes": sorted(path.name for path in inside.NOTES.glob("*") if path.name != "nginx"),
            "start": {**first, "said": (inside.NOTES / "nginx").read_text()[-400:]},
            "found": packages(), **all_commands(how)}


if __name__ == "__main__":
    print(json.dumps(after_start(*sys.argv[1:])))
