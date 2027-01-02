"""The customers of client.py, but nobody asks machine c until the last look.

c is hibernated in these trials, and the trial wakes it before the last look. A customer who asks
it before gets no answer for two minutes, and then the client ends late (seen on Virtax 0.1.29).

usage: quiet.py CLIENT FOLDER A C D       CLIENT is the file of client.py, the rest are its words
"""
import importlib.util
import sys


def load(path):
    """The client, from its file."""
    spec = importlib.util.spec_from_file_location("client", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def calm(client):
    """The same customers without the one that watches c."""
    class Calm(client):
        def customers(self, ready):
            return [one for one in client.customers(self, ready) if one[1:] != ("c",)]
    return Calm


if __name__ == "__main__":
    if len(sys.argv) != 6:
        sys.exit(__doc__[__doc__.index("usage:"):])
    real = load(sys.argv[1])
    real.Client = calm(real.Client)
    sys.exit(real.main(*sys.argv[2:]))
