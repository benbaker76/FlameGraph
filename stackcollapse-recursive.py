#!/usr/bin/env python3
#
# stackcollapse-recursive.py   Collapse direct recursive backtraces
#
# Post-process a stack list and merge direct recursive calls:
#
# Example input:
#
#     main;recursive;recursive;recursive;helper 1
#
# Output:
#
#     main;recursive;helper 1
#
# Translated from stackcollapse-recursive.pl by Gabriel Corona.

import argparse
import fileinput
import re
import sys
from collections import defaultdict


def main():
    parser = argparse.ArgumentParser(
        description="Collapse direct recursive backtraces in folded stacks.",
    )
    parser.add_argument("infile", nargs="*", default=["-"],
                        help="input file(s) (default: stdin)")
    args = parser.parse_args()

    stacks = defaultdict(float)
    line_re = re.compile(r'^(.*)\s+?(\d+(?:\.\d*)?)$')

    for line in fileinput.input(files=args.infile):
        line = line.rstrip('\n')
        m = line_re.match(line)
        if m:
            stack_str = m.group(1)
            value = float(m.group(2))
            frames = stack_str.split(";")

            # Remove consecutive duplicate frames
            result = []
            last = ""
            for frame in frames:
                if frame != last:
                    result.append(frame)
                    last = frame

            stacks[";".join(result)] += value

    for k in sorted(stacks.keys()):
        print(f"{k} {stacks[k]:g}")


if __name__ == "__main__":
    main()
