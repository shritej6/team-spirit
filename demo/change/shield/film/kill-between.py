#!/usr/bin/env python3
"""Runs a program, and kills it when it has said that the first server is changed: the program
and all it started, with SIGKILL. usage: kill-between.py PROGRAM [ARGUMENT...]"""
import os
import signal
import subprocess
import sys

if len(sys.argv) < 2:
    sys.exit(__doc__)
program = subprocess.Popen(sys.argv[1:], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, text=True, start_new_session=True)
for line in program.stdout:
    print(line, end="", flush=True)
    if line.startswith("changed "):
        os.killpg(program.pid, signal.SIGKILL)
        print("*** killed ***", flush=True)
        break
program.wait()
