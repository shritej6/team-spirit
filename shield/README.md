# Quantum-safe shield

Switches a **running** nginx to the key exchange `X25519MLKEM768`, and back. No restart, no new configuration, and open connections stay open.

**Why:** someone can record encrypted traffic today and open it later with a large quantum computer. The new key exchange combines today's X25519 with ML-KEM-768 (FIPS 203), which is designed to resist that. nginx on Ubuntu 24.04 uses OpenSSL 3.0, which does not know it.

## Use
```
scripts/build-shield.sh
sudo python3 shield/shield.py status --pid "$(cat /run/nginx.pid)"
sudo python3 shield/shield.py apply  --pid "$(cat /run/nginx.pid)"
sudo python3 shield/shield.py undo   --pid "$(cat /run/nginx.pid)"
```
`python3 shield/probe.py HOST:443` shows what any TLS 1.3 server picks. It needs no crypto library.

## How it works
1. **Ask:** the controller finds nginx's listening ports and asks which key exchanges they accept.
2. **Check:** the files are loaded in a throwaway program first. A damaged file crashes there, not in nginx.
3. **Enter:** `inject` waits until nginx's main thread waits for events. There it holds no lock. It then calls `dlopen` in that thread and lets go.
4. **Prepare:** the agent loads the provider and finds OpenSSL's group table by its contents. It must find exactly one. It then points two of nginx's imports at itself. Nothing has changed for clients yet.
5. **Switch:** one 4-byte write to a page that all nginx processes share. From then on, each accepted connection gets the new group first, then the groups it had.
6. **Verify:** new connections must use the new group, and the old groups must still be accepted. If not, the switch goes back.

**Undo** is the same 4-byte write. Workers that nginx starts later, after a reload or a crash, inherit the agent from the master process.

## Limits
- Connections that are already open keep their old keys. Only new ones are quantum-safe.
- Key exchange only. Certificates and signatures do not change.
- The client must support it too, and must send a key for it at once. Others keep the old key exchange. TLS 1.2 does not change.
- nginx with shared OpenSSL 3.0 on x86-64. Any other version is refused.
- A full restart or a binary upgrade of nginx goes back to the old state. Run `apply` again.
- All ports of one nginx must accept the same groups, or `apply` refuses. Ports without TLS 1.3 are listed by `status`.
- `apply` needs root. After `undo` the agent stays loaded but passive.

## Tests
`sudo scripts/test-shield.sh` runs a private nginx with 50 open connections and new ones arriving all the time. The load client is written in Go, which has its own TLS library. It checks every byte and never reconnects quietly. Planted faults: wrong OpenSSL version, unknown table layout, damaged provider, damaged agent, unknown group, and a change without effect.

[results/shield-upgrades.jsonl](../results/shield-upgrades.jsonl) names `b0155aa` as the tested commit. Its author was changed before the push: `44e1312` here has exactly the same files.
