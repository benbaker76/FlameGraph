#!/usr/bin/env python3
#
# stackcollapse-stap.py     collapse multiline SystemTap stacks
#                            into single lines.
#
# Parses a multiline stack followed by a number on a separate line, and
# outputs a semicolon separated stack followed by a space and the number.
# If memory addresses (+0xd) are present, they are stripped, and resulting
# identical stacks are collapsed with their counts summed.
#
# USAGE: ./stackcollapse-stap.py infile > outfile
#
# Example input:
#
#  0xffffffff8103ce3b : native_safe_halt+0xb/0x10 [kernel]
#  0xffffffff8101c6a3 : default_idle+0x53/0x1d0 [kernel]
#  0xffffffff81013236 : cpu_idle+0xd6/0x120 [kernel]
#  0xffffffff815bf03e : rest_init+0x72/0x74 [kernel]
#  0xffffffff81aebbfe : start_kernel+0x3ba/0x3c5 [kernel]
#       2404
#
# Example output:
#
#  start_kernel;rest_init;cpu_idle;default_idle;native_safe_halt 2404
#
# Input may contain many stacks as generated from SystemTap.
#
# Translated from stackcollapse-stap.pl by Brendan Gregg.

import argparse
import fileinput
import re
import sys
from collections import defaultdict


def main():
    parser = argparse.ArgumentParser(
        description="Collapse multiline SystemTap stacks into single lines.",
    )
    parser.add_argument("infile", nargs="*", default=["-"],
                        help="input file(s) (default: stdin)")
    args = parser.parse_args()

    collapsed = defaultdict(int)
    stack = []

    count_re = re.compile(r'^\s*(\d+)+$')
    offset_re = re.compile(r'\+[^+]*$')
    addr_re = re.compile(r'.* : ')

    for line in fileinput.input(files=args.infile):
        line = line.rstrip('\n')

        m = count_re.match(line)
        if m:
            count = int(m.group(1))
            if stack:
                collapsed[";".join(stack)] += count
            stack = []
            continue

        if re.match(r'^\s*$', line):
            continue

        frame = line.strip()
        # strip offset
        frame = offset_re.sub('', frame)
        # strip address prefix (e.g. "0xffffffff8103ce3b : ")
        frame = addr_re.sub('', frame)

        if frame == "":
            frame = "-"

        # prepend to stack (stacks are built bottom-up)
        stack.insert(0, frame)

    for k in sorted(collapsed.keys()):
        print(f"{k} {collapsed[k]}")


if __name__ == "__main__":
    main()
