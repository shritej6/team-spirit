# Quantum-safe shield

Switches a **running** nginx to the key exchange `X25519MLKEM768`, and back. nginx needs no restart and no new configuration, and open connections stay open. A key exchange is the step in which a client and a server agree on a secret key. OpenSSL calls each kind a group.

**Why:** someone can record encrypted traffic today and open it later with a large quantum computer. The new key exchange combines today's X25519 with ML-KEM-768 (FIPS 203), which is designed to resist that. nginx on Ubuntu 24.04 uses OpenSSL 3.0, which does not know it.

## Use
To build it: Ubuntu 24.04 on x86-64, with `gcc`, `cmake`, `ninja-build` and `libssl-dev`. The tests also need `nginx-light` and Go.
```
scripts/build-shield.sh
sudo python3 shield/shield.py status --pid "$(cat /run/nginx.pid)"
sudo python3 shield/shield.py apply  --pid "$(cat /run/nginx.pid)"
sudo python3 shield/shield.py undo   --pid "$(cat /run/nginx.pid)"
```
`python3 shield/probe.py HOST:443` shows what any TLS 1.3 server picks. It needs no crypto library.

`apply` alone changes a server directly. On Virtax, rehearse first, from any place that has `vx`:
```
python3 shield/planner.py HOST:443 --openssl 3.0.13 >proposal.json   # scan and propose
jq .plan proposal.json >plan.json
python3 shield/rehearse.py plan.json --machine ID                    # look, copy, try, judge, look again, apply
```
With `--dry-run`, `rehearse.py` stops after the judge. The machine needs this folder, with its build, in `/opt/shield`, and Python 3.

## How the code is divided
| File | What it does |
|---|---|
| `shield.py` | The commands `status`, `apply` and `undo`. It checks each change with new connections, and switches back when a check fails |
| `nginx.py` | One running nginx: its processes, its ports, its OpenSSL version, the control file, and the files of the shield in `/var/lib/qshield` |
| `probe.py` | Asks a TLS 1.3 server which key exchange it picks and which ones it accepts. It reads only the first message of the server |
| `agent/inject.c` | The program `inject`: loads the agent into one process of nginx, at a moment when that is safe |
| `agent/other_libc.h` | Part of `inject`: finds `dlopen` when nginx uses another libc file than `inject` does |
| `agent/agent.c` | The agent, a library inside nginx. It adds the new group to OpenSSL's table and offers it on each connection that nginx accepts |
| `plan.py` | The strict format check of a plan, and the fixed rules that make a plan without AI |
| `planner.py` | Scans a server and asks Claude for a plan |
| `rehearse.py` | Tries a plan on a copy of a live machine, and applies it only if that machine did not change |
| `virtax.py` | Runs commands in a Virtax machine, makes the sealed copy, and removes all of it |
| `trial.py` | Runs in the copy: upgrades, measures, undoes, and prints facts |
| `judge.py` | Compares the facts with fixed rules |
| `tests/` | The tests, with a private nginx (`bench.py`) and a load client (`load.go`) |

`scripts/build-shield.sh` builds the agent, `inject` and the provider into `build/`. A provider is a library that adds algorithms to OpenSSL. Ours is `oqsprovider.so` from Open Quantum Safe, at a fixed commit.

The **control file** is one page of memory that all nginx processes share. It holds a magic number, the mode (1 is on, 0 is off) and the list of groups. `nginx.py` writes it, and the agent only reads it.

## Rehearsal
1. **Format:** `plan.py` accepts only the fields and names it knows. A plan holds no commands.
2. **Look:** `rehearse.py` notes what the live server is (the list below), before it is copied.
3. **Copy:** `virtax.py` captures the live machine and starts a copy from its memory, alone on its own network with no way out. The copy has the same keys and the same random state, so it must never meet a real client. All that is made for it (point, network, disk, machine) carries a label of this rehearsal alone, `team-spirit-rehearsal=...`, which is printed first. A point is the saved state of a machine. At the end, `virtax.py` finds and removes what carries that label. It also does so after Ctrl-C, and when a call of `vx` failed or gave no answer after it had made something. Nothing else is ever removed.
4. **Trial:** `trial.py` runs in the copy. It holds connections open, applies the plan, makes old and quantum-safe requests, and undoes the plan.
5. **Judge:** `judge.py` compares the facts with fixed rules. One broken rule refuses the plan, and the real server stays as it was.
6. **Apply:** the real machine looks at itself again. It applies the plan only if it is still the server that was copied, at once and in the same program. The shield verifies the new connections. Then the machine looks a last time. If something changed during the upgrade, the switch goes back.

If something of a copy cannot be removed in about 2 minutes, the plan is refused, the exit code is 1, and the report names each thing by its id. The same holds if Virtax does not say what is left.

**What counts as a change of the server**, so that the plan is refused, nothing is done, and the report names it:

| Part | Why |
|---|---|
| Main process: its number and start time | Another nginx was not tried |
| Each program and library in use by the main process and by its workers: the contents in use, and the contents of that file on the disk now | The upgrade changes this code in memory. Our check of the files uses the libraries on the disk, so an updated package counts, also before a restart |
| Configuration: the main file, each included one, and the certificates and keys they name. Contents, not dates | The next reload would start a server that was not tried |
| Answers: the ports, and the key exchanges that each accepts | This finds a reload that loads an older change of the files |
| The shield: its files in the machine, and what an earlier upgrade left | The plan was tried with other files, or from another state |

**What does not count:** the numbers and the count of the workers, and open connections. nginx replaces workers in each reload and after a crash, and the shield goes into the workers that are there. A worker that just started has not loaded all of its code yet. So the machine looks up to four times, half a second apart, before it says "changed".

**Planner:** Claude proposes a plan from the OpenSSL version and the names of the groups. Nothing else about the server is sent. If it fails or its plan does not pass the format check, fixed rules make the plan. Claude has no vote in the judgement.

## How it works
1. **Ask:** the controller finds nginx's listening ports and asks which key exchanges they accept.
2. **Check:** the files are loaded in a throwaway program first. A damaged file crashes there, not in nginx.
3. **Enter:** `inject` waits until nginx's main thread waits for events. There the thread holds no lock. `inject` then sends it once through a small routine, which loads the agent and returns to the same place by itself. From that moment nginx needs no help, so the upgrade can be killed at any time.
   **After an update of libc** nginx still uses the older file, which is no longer on the disk. The kernel still gives us that file (`/proc/PID/map_files`). `inject` compares all its constant parts, code too, with nginx's memory. If a byte differs, it refuses before it stops nginx.
4. **Prepare:** the agent loads the provider and finds OpenSSL's group table by its contents. It must find exactly one. It then points two of nginx's imports (functions that nginx calls in OpenSSL) at itself. Nothing has changed for clients yet.
5. **Switch:** one 4-byte write to the mode in the control file. From then on, each accepted connection gets the new group first, then the groups it had.
6. **Verify:** new connections must use the new group, and the old groups must still be accepted. If not, the switch goes back.

**Undo** is the same 4-byte write. Workers that nginx starts later, after a reload or a crash, inherit the agent from the master process.

## Limits
- Connections that are already open keep their old keys. Only new ones are quantum-safe.
- Key exchange only. Certificates and signatures do not change.
- The client must support it too, and must send a key for it at once. Others keep the old key exchange. TLS 1.2 does not change.
- nginx with shared OpenSSL 3.0 on x86-64. Any other version is refused.
- **Libraries that were updated on the disk while nginx runs:** this works, and was tried with Ubuntu 24.04's own packages of libc and OpenSSL. Damaged files, a libc whose code was changed in memory (also by a tracing tool) and glibc before 2.34 are refused. The check of our files (step 2) uses the libraries on the disk. So a disk with an OpenSSL other than 3.0 is refused too.
- nginx in a container must be upgraded from inside it, where it can see our files. From outside, `status` works and `apply` refuses.
- A full restart or a binary upgrade of nginx goes back to the old state. Run `apply` again.
- All ports of one nginx must accept the same groups, or `apply` refuses. Ports without TLS 1.3 are listed by `status`.
- If nginx needs over 5 seconds to load the agent, `apply` says "refused: the agent takes too long" and stops waiting, but nginx may still finish loading it. The agent is then passive, as after `undo`: new connections keep the old key exchange, and nobody is cut off. `apply` can be run again.
- **Between the last look and the upgrade** a part of a second remains. In two real runs (nested) the look began 180 and 224 ms before the upgrade (`looked_ms_before` in the report), and the upgrade took 119 and 170 ms. nginx is not held still for that. A change in this time is found by the look after it and undone, but for that moment new connections can have the new key exchange on a changed server. After that last look nobody watches.
- The comparison does not see code that was changed only in memory, a file named with a variable (`$ssl_server_name.crt`), or a reload that loads an older change of a setting which changes no port and no key exchange.
- If the rehearsal is ended with `kill -9`, or its computer stops, the copy stays. Find it by the label that was printed first: `vx machine list --label ...`, and the same for `disk`, `network` and `point`. A thing that Virtax makes more than about 4 seconds after its call was given up can stay too.
- `apply` needs root. After `undo` the agent stays loaded but passive.

## Tests
`sudo scripts/test-shield.sh` upgrades a private nginx under load: up to 50 open connections, and new ones all the time. The load client is written in Go, which has its own TLS library. It checks every byte, and counts a lost connection as an error. The planted faults are: wrong OpenSSL version, unknown table layout, damaged provider, damaged agent, missing part, unknown group, other groups on an upgraded server, and a change without effect.

The rehearsal tests there use a second nginx in place of a copy. `scripts/test-rehearsal.sh` uses real copies on a Virtax cluster. It also plants calls of `vx` that fail or stay silent after they made a point or a machine, and a removal that is refused. And it restarts a live server, gives it a new setting, or reloads it during its rehearsal. Tests that need Linux are skipped on other systems; `test-shield.sh` fails if one is skipped. `python3 shield/tests/thousand.py 1000 FILE 3` repeats the 1,000 upgrades.

**Killed in the middle:** the tests kill the upgrade just before each of its 52 steps, each time on a fresh nginx. Every old connection must answer, new customers must be served, and a second upgrade must finish the work. They also kill it at 20 moments while nginx runs our routine, under load: ten in the main process and ten in a worker. This found a fault in the older shield: it called into nginx step by step, and nginx crashed when the shield died in between. `scripts/test-upgrade.sh` does the same in copies of one Virtax machine, for the older shield too.

**Updated under nginx:** `.github/workflows/library.yml` updates libc and OpenSSL while nginx serves, and then runs every command, the rehearsal and the kill test. `test_library.py` plants damage in the libc file: cut off, a symbol missing, another build, places outside of the file, and 3,000 copies with damage by chance. Each is refused, or gives the right addresses.

[The results](../results/README.md#1000-live-upgrades) list each run of 1,000 and the code it tested.
