# Quantum-safe shield

Switches a **running** nginx to the key exchange `X25519MLKEM768`, and back. No restart, no new configuration, and open connections stay open.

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
python3 shield/rehearse.py plan.json --machine ID                    # copy, try, judge, apply
```
The machine needs this folder, with its build, in `/opt/shield`, and Python 3.

## Rehearsal
1. **Format:** `plan.py` accepts only the fields and names it knows. A plan holds no commands.
2. **Copy:** `virtax.py` captures the live machine and starts a copy from its memory, alone on its own network with no way out. The copy has the same keys and the same random state, so it must never meet a real client. It is always removed.
3. **Trial:** `trial.py` runs in the copy. It holds connections open, applies the plan, makes old and quantum-safe requests, and undoes the plan.
4. **Judge:** `judge.py` compares the facts with fixed rules. One broken rule refuses the plan, and the real server stays as it was.
5. **Apply:** the same plan goes to the real machine, which verifies itself again.

**Planner:** Claude proposes a plan from the OpenSSL version and the list of groups; nothing else is sent. If it fails or its plan does not pass the format check, fixed rules make the plan. Claude has no vote in the judgement.

## How it works
1. **Ask:** the controller finds nginx's listening ports and asks which key exchanges they accept.
2. **Check:** the files are loaded in a throwaway program first. A damaged file crashes there, not in nginx.
3. **Enter:** `inject` waits until nginx's main thread waits for events. There it holds no lock. It then sends that thread once through a small routine, which loads the agent and returns to the same place by itself. From that moment nginx needs no help, so the upgrade can be killed at any time.
   **After an update of libc** nginx still uses the older file, which is no longer on the disk. Then the kernel gives us that file (`/proc/PID/map_files`). `inject` takes the addresses from it only if all its constant parts, code too, are byte for byte the same in nginx's memory. Otherwise it refuses, before it stops nginx.
4. **Prepare:** the agent loads the provider and finds OpenSSL's group table by its contents. It must find exactly one. It then points two of nginx's imports at itself. Nothing has changed for clients yet.
5. **Switch:** one 4-byte write to a page that all nginx processes share. From then on, each accepted connection gets the new group first, then the groups it had.
6. **Verify:** new connections must use the new group, and the old groups must still be accepted. If not, the switch goes back.

**Undo** is the same 4-byte write. Workers that nginx starts later, after a reload or a crash, inherit the agent from the master process.

## Limits
- Connections that are already open keep their old keys. Only new ones are quantum-safe.
- Key exchange only. Certificates and signatures do not change.
- The client must support it too, and must send a key for it at once. Others keep the old key exchange. TLS 1.2 does not change.
- nginx with shared OpenSSL 3.0 on x86-64. Any other version is refused.
- **Libraries that were updated on the disk while nginx runs:** works, tried with Ubuntu 24.04's own packages of libc and OpenSSL. Damaged files, a libc whose code was changed in memory (also by a tracing tool) and glibc before 2.34 are refused. The check of our files (step 2) uses the libraries on the disk, so a disk with an OpenSSL other than 3.0 is refused too.
- nginx in a container must be upgraded from inside it, where it can see our files. From outside, `status` works and `apply` refuses.
- A full restart or a binary upgrade of nginx goes back to the old state. Run `apply` again.
- All ports of one nginx must accept the same groups, or `apply` refuses. Ports without TLS 1.3 are listed by `status`.
- If nginx needs over 5 seconds to load the agent, `apply` says "refused: the agent takes too long" and stops waiting, but nginx may still finish loading it. The agent is then passive, as after `undo`: new connections keep the old key exchange, and nobody is cut off. `apply` can be run again.
- `apply` needs root. After `undo` the agent stays loaded but passive.

## Tests
`sudo scripts/test-shield.sh` runs a private nginx with 50 open connections and new ones arriving all the time. The load client is written in Go, which has its own TLS library. It checks every byte and never reconnects quietly. Planted faults: wrong OpenSSL version, unknown table layout, damaged provider, damaged agent, missing part, unknown group, other groups on an upgraded server, and a change without effect.

The rehearsal tests there use a second nginx in place of a copy. `scripts/test-rehearsal.sh` uses real copies on a Virtax cluster. `python3 shield/tests/thousand.py 1000 FILE 3` repeats the 1,000 upgrades.

**Killed in the middle:** the tests kill the upgrade just before each of its 52 steps, each time on a fresh nginx. Every old connection must answer, new customers must be served, and a second upgrade must finish the work. They also kill it at 20 moments while nginx runs our routine, under load: ten in the main process and ten in a worker. This found a real fault: the older shield called into nginx step by step, and nginx crashed when the shield died in between. `scripts/test-upgrade.sh` does the same in copies of one Virtax machine, for the older shield too.

**Updated under nginx:** `.github/workflows/library.yml` updates libc and OpenSSL while nginx serves, and then runs every command, the rehearsal and the kill test. `test_library.py` plants damage in the libc file: cut off, a symbol missing, another build, places outside of the file, and 3,000 copies with damage by chance. Each is refused, or gives the right addresses.

[The results](../results/README.md#1000-live-upgrades) list each run of 1,000 and the code it tested.
