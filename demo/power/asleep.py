"""Runs in the machine: a change that waits at a step, and then goes on.

While it waits, the whole machine is hibernated, or nothing else happens: that
is the plain pause to compare with. Some customers ask for the page all the
time, others hold a connection and ask again at the end. inside.py calls this.
"""
import json
import threading
import time

import inside
from inside import mission

# nginx ends a connection by itself after 1,000 requests. At this pace, a busy
# customer stays far below that in the longest wait.
BETWEEN = 0.2


class Traffic:
    """Customers who never stop asking, each on one connection, and some on
    every worker process of nginx."""

    def __init__(self, server):
        busy = mission.Customers(server)
        self._page, self._over, self.customers = busy.page, threading.Event(), len(busy.old)
        self.answered, self.longest, self.failed, self._lock = 0, 0.0, [], threading.Lock()
        self._threads = [threading.Thread(target=self._ask, args=(client,)) for client in busy.old]
        for thread in self._threads:
            thread.start()

    def _ask(self, client):
        while not self._over.is_set():
            begun = time.monotonic()
            came = mission.ask(client, self._page)
            took = time.monotonic() - begun
            with self._lock:
                self.longest = max(self.longest, took)
                if came != mission.GOOD:
                    self.failed.append(f"{came} after {took:.1f} s")
                    return
                self.answered += 1
            time.sleep(BETWEEN)

    def end(self):
        """Stops the customers. Returns how many answers came, the longest wait, and who failed."""
        self._over.set()
        for thread in self._threads:
            thread.join()
        return {"customers": self.customers, "answered": self.answered, "longest_s": round(self.longest, 2), "failed": self.failed}


def clocks():
    """The two clocks of the machine: seconds since its start, and the time of day."""
    return {"uptime": inside.uptime(), "hour": time.time()}


def hold_at(number, seen):
    """Makes steps.run wait just before step `number`, and go on after it. `seen` gets the
    clocks from before and after the wait."""
    class Holding(mission.steps.Namer):
        count = 0

        def step(self, pid, call, args):
            name = super().step(pid, call, args)
            if name:
                self.count += 1
                if self.count == number:
                    wait_here(seen)
            return name
    mission.steps.Namer = Holding


def wait_here(seen):
    """Tells the host that the step is reached, and waits for its note `go on`."""
    seen["before"] = clocks()
    inside.tell("held", seen["before"]["uptime"])
    inside.wait_for("go on")
    seen["after"] = clocks()


def ended(server, how, code, reply):
    """(how the change ended, what is wrong with that)"""
    chosen = {mission.chosen(mission.shield.tls_ports(server)[0][0]) for _ in range(8)}
    if code == 0:
        return "finished", [] if chosen == {mission.NEW} else [f"it says done, and the key exchange is {sorted(chosen)}"]
    if "error" in reply:
        return "undone", [] if mission.NEW not in chosen else ["it says refused, and is quantum-safe"]
    return f"ended with {code}", ["the change broke off"]


def run(customers, master, order, known):
    """Runs the change with its wait, under traffic, to its end. Returns (passed, words, facts).
    Raises SystemExit when the change did not take the known steps: then there is no verdict."""
    how, number, seen = order["how"], order["number"], {}
    server = mission.Server(master)
    traffic = Traffic(server)
    hold_at(number, seen)
    names = {pid: f"worker {n}" if n else "master" for n, pid in enumerate(server.processes())}
    with open(inside.NOTES / "reply", "w+", encoding="utf-8") as reply:
        steps, code = mission.steps.run(mission.command(how, master), names, stdout=reply)
        if number == 0:                   # 0: the wait comes after the last step
            wait_here(seen)
        reply.seek(0)
        said = reply.read().strip()
    busy = traffic.end()
    if steps[:number] != known[:number]:
        raise SystemExit(f"the change took other steps: {steps}")
    end, wrong = ended(server, how, code, json.loads(said or "{}"))
    wrong += customers.cut_off()
    if busy["failed"]:
        wrong.append(f"{len(busy['failed'])} of {busy['customers']} busy customers: {busy['failed'][0]}")
    if end == "undone":
        wrong += mission.again(customers, master, how)
    wrong += customers.main_process()
    return not wrong, f"{end}; " + ("; ".join(wrong) or "nobody cut off"), {
        "end": end, "reply": said[:300], "traffic": busy, "clocks": seen, "steps": len(steps)}
