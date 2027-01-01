# Ubuntu's own update, stopped halfway

Everybody who runs a web server updates its packages. What does the owner meet if that update is killed, or if the power goes, in the middle? Here `apt` installs newer libc, OpenSSL and nginx packages on a running nginx with customers. Nothing in `apt`, `dpkg` or the packages is changed.

The update is held just before one of its steps. Virtax saves the machine's memory and disk of that instant. Three machines start from it:

- **Kill:** with its memory. `apt` and all that it started are killed.
- **Power cut:** from a copy of the disk alone. What Linux had not yet written is lost.
- **Goes on:** with its memory. The update runs to its end.

Each step is saved twice: as soon as it is reached, and after it was held for 8 seconds. By then Linux has put a part of the writes on the disk. From the second save, only the kill and the power cut are tried.

## What was tried
- **The server:** Ubuntu 24.04 with the versions that it came out with, updated to the packages of the day of the run ([versions](../results/packages.txt)). One file system, ext4.
- **A step** is a system call that changes the disk, or that waits for the disk. A row of writes to one file is one step. Steps on logs and in memory folders do not count.
- **Which steps:** all steps on files that nginx needs to start (nginx, libc, its loader, both OpenSSL libraries, the loader's list, nginx's settings), and others at equal distances from the first to the last. `demo/packages/points.py` is the rule.
- **A second change:** the owner adds a module to the running nginx (`libnginx-mod-stream`, from Ubuntu). nginx loads its file at each start. An update gives new words to files that exist. This one makes files with new names. apt also brings nginx to the newest version, and leaves libc and OpenSSL as they are.
- **Two settings of dpkg**, for each of the two changes:
  - `apt`: dpkg as a normal Ubuntu server has it.
  - `unsafe`: with the setting `force-unsafe-io`, which Ubuntu's own container image has. A machine that is made from that image has it too. dpkg's manual says that it can lose data. So damage there is what the manual warns of ("causing zero-length files on abrupt system crashes"), not a fault of dpkg.
- **Customers:** open connections on both worker processes, 8 new customers for each look, and one download that had begun.

## The rules
Written and committed before the first full run. They are `demo/packages/judge.py`. A machine fails if one of these is true:

1. A customer from before gets nothing, also after connecting again. Or a new customer does not get the right page. Or the download is cut off or wrong.
2. nginx does not start again, or then serves a wrong page.
3. nginx does not start after the two usual repair commands: `dpkg --configure -a`, and then `apt-get -f install` if something is still open.
4. The update cannot be run again to its end. Or dpkg still reports a problem then, or a file is not as its package says, or has the words of neither version.

These are notes, which are counted, and not failures: an unfinished package, because dpkg's manual says that this can be so; and a repair that needs more than the two commands, if running the update again completes it. A machine without a verdict is "unknown", and never passed.

Four short tries came before, to find errors of the test itself ([1](https://github.com/shritej6/team-spirit/actions/runs/53151084701), [2](https://github.com/shritej6/team-spirit/actions/runs/53153100470), [3](https://github.com/shritej6/team-spirit/actions/runs/53154095738), [4](https://github.com/shritej6/team-spirit/actions/runs/53155044838)). They changed this: nginx starts by its full path, as on Ubuntu; the old packages are now in `apt`'s folder too, as a server with a network would fetch them, and the package of nginx may replace the nginx that runs, as on a server with systemd. Before that, `apt-get -f install` could not finish in this machine, which an owner would not see.

## What we expected
Points 1 to 6 were written before the first full run, and point 7 after it, before the second.

1. **Normal dpkg:** no machine fails, neither after a kill nor after a power cut. dpkg waits for the disk before it gives a file its final name.
2. In many machines dpkg reports an unfinished package. At first we expected that the two usual commands repair each. The tries showed that they do not while libc or OpenSSL is unpacked, and that running the update again does. So rule 3 was made less strict before the full run: it had counted this as a failure. We now expect it for kills and for power cuts alike, and also in a machine with a network.
3. **`force-unsafe-io`:** some power cuts at 8 seconds leave empty or damaged files that the kill from the same instant does not have. We do not know if nginx still starts.
4. When nginx is replaced, it closes idle connections. Those customers connect again and are served. This is normal.
5. **Planted faults are found:** half-written settings of nginx (runs on, does not start again), a half-written page, and a half-written package list of dpkg (no repair works).
6. **The control**, a finished update and a normal stop and start, passes.
7. **The module, added after the first full run.** That run found no torn file with `force-unsafe-io`, against point 3. We think the reason is ext4: it writes a file out when it gets the name of an older file. A file with a new name has no such help. So we expect: with dpkg's normal setting no machine fails. With `force-unsafe-io`, some power cuts leave the module's file empty and nginx does not start, and the kill from the same instant passes. dpkg then reports nothing.
