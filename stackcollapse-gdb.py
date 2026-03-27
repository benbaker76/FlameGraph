#!/usr/bin/env python3
#
# stackcollapse-gdb.py   Collapse GDB backtraces
#
# Parse a list of GDB backtraces as generated with the poor man's
# profiler [1]:
#
#   for x in $(seq 1 500); do
#      gdb -ex "set pagination 0" -ex "thread apply all bt" -batch -p $pid 2> /dev/null
#      sleep 0.01
#    done
#
# [1] http://poormansprofiler.org/
#
# Translated from stackcollapse-gdb.pl by Gabriel Corona.

import argparse
import fileinput
import re
import sys
from collections import defaultdict


def main():
    parser = argparse.ArgumentParser(
        description="Collapse GDB backtraces into single lines.",
    )
    parser.add_argument("infile", nargs="*", default=["-"],
                        help="input file(s) (default: stdin)")
    args = parser.parse_args()

    stacks = defaultdict(int)
    current = ""

    frame_re = re.compile(r'^#[0-9]* *([^ ]*) ([^ ]*) ([^ ]*) ([^ ]*)')
    hex_re = re.compile(r'^0x[a-zA-Z0-9]*$')

    for line in fileinput.input(files=args.infile):
        line = line.rstrip('\n')

        if line.startswith("Thread"):
            current = ""
        else:
            m = frame_re.match(line)
            if m:
                function = m.group(3)
                alt = m.group(1)
                if not hex_re.match(alt):
                    function = alt
                if current == "":
                    current = function
                else:
                    current = function + ";" + current
            elif current != "":
                stacks[current] += 1
                current = ""

    # Handle last stack if file doesn't end with a non-frame line
    if current != "":
        stacks[current] += 1

    for k in sorted(stacks.keys()):
        print(f"{k} {stacks[k]}")


if __name__ == "__main__":
    main()
