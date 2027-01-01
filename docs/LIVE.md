# Rehearse a risky change on the server that runs now

**The question:** a fresh nginx for each test is faster than a copy ([measured](../results/README.md#is-a-copy-cheaper-than-a-new-start-for-nginx-no)). But a fresh nginx is not the server that runs now. Does that ever change the answer?

`scripts/test-live.sh` does both, on a GitHub runner (nested):
1. **A live nginx** in a Virtax machine. 20 or more customers in the same machine and 8 in another one ask for pages all the time.
2. **One save.** The machine is saved once, in the middle of its work. The customers in the other machine measure how long it stands still.
3. **The kill test on copies.** The upgrade is killed before each of its steps, each in its own copy without a network, with the checks of `demo/upgrade`.
4. **The live machine is upgraded only if** no copy failed, none is unknown, each copy was closed off and equal to the live machine, the independent checker agrees, and the live machine has not changed since the save. If not, it stays as it is, and the report names the step.
5. **The other way:** nginx is started from the disk of the live machine, as the disk was at the save. The same kill test runs on copies of that.

## The states
Written down before the first run. Each can come from ordinary work, and a restart ends it.

| State | What happened before | What we expect, from reading the code |
|---|---|---|
| `just-started` | nothing | no difference |
| `openssl-updated` | Ubuntu's update of OpenSSL is on the disk. nginx still uses the older file | the kill test passes both ways |
| `libc-updated` | the same with libc | the copy is refused: the shield wants the libc of nginx and of the disk to be the same file |
| `nginx-updated` | the same with nginx | not known |
| `config-changed` | one more site in the configuration, not loaded | no difference |
| `config-unfinished` | somebody is in the middle of a change | a fresh nginx does not start |
| `worker-draining` | a reload, while a customer loads a big file: the old worker stays | not known |
| `long-use` | 50 reloads and 5,000 requests | no difference |
| `older-43`, `-50`, `-60`, `-91`, `-94` | the older shield was killed before that step: one for each kind of thing that it leaves, of those where nginx still serves | not known |

We do not know how common each state is. The two states with an updated library are not the normal end of an update: [Ubuntu 24.04 has a tool, `needrestart`, that restarts services after one](https://discourse.ubuntu.com/t/needrestart-changes-in-ubuntu-24-04-service-restarts/44671). They come when a server is kept out of that, or does not have the tool, as our small image.
