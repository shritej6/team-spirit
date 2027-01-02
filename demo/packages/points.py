"""At which steps is the update held? A fixed rule, written down before the runs.

1. Every step on a file that nginx needs to start: the nginx program, libc, its
   loader, OpenSSL's two libraries, the loader's list, nginx's settings, and the
   module that is added to nginx. But not the steps that only set its owner, rights
   or time: the words in it stay the same.
2. From all other steps, as many as there is time for, at equal distances, with
   the first and the last. So no part of the update is left out by taste.
   If the steps of rule 1 use up the number that was asked for, there are none of these.
"""
import re

NEEDED = re.compile(r"/(libc\.so\.6|ld-linux-x86-64\.so\.2|libssl\.so\.3|libcrypto\.so\.3|sbin/nginx|"
                    r"ld\.so\.cache|ngx_stream_module\.so|[\w-]*mod-stream\.conf|etc/nginx/(nginx\.conf|mime\.types))[~.\w?-]*$")


def numbered(names):
    """[name, which time it comes]: the same step in each run, also when another
    step comes in between by chance."""
    seen, found = {}, []
    for name in names:
        seen[name] = seen.get(name, 0) + 1
        found.append([name, seen[name]])
    return found


def even(things, count):
    """`count` of them at equal distances, with the first and the last."""
    if count >= len(things):
        return list(things)
    if count < 2:
        return things[:count]
    return [things[round(at * (len(things) - 1) / (count - 1))] for at in range(count)]


def chosen(names, most):
    """The steps to hold at, in the order of the update. `most` limits only rule 2: every
    step of rule 1 is taken, also when there are more of them."""
    every = numbered(names)
    needed = [at for at, (name, _) in enumerate(every) if NEEDED.search(name) and not name.startswith("set ")]
    other = [at for at in range(len(every)) if at not in set(needed)]
    return [every[at] for at in sorted(needed + even(other, max(0, most - len(needed))))]
