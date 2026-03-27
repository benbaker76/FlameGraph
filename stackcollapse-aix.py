#!/usr/bin/env python3
#
# stackcollapse-aix  Collapse AIX /usr/bin/procstack backtraces
#
# Parse a list of backtraces as generated with the poor man's aix-perf.py
# profiler

import argparse
import sys
import re
from collections import defaultdict


def main():
    parser = argparse.ArgumentParser(
        description='Collapse AIX /usr/bin/procstack backtraces')
    parser.add_argument('infile', nargs='?', type=argparse.FileType('r'),
                        default=sys.stdin,
                        help='Input file (default: stdin)')
    args = parser.parse_args()

    process = ""
    current = ""
    stacks = defaultdict(int)

    for line in args.infile:
        line = line.rstrip('\n')

        m = re.match(r'^(\d+):', line)
        if m:
            if current != "":
                current = process + ";" + current
                stacks[current] += 1
                current = ""
            m2 = re.match(r'^\d+: ([^ ]*)', line)
            if m2:
                process = m2.group(1)
            current = ""

        elif re.match(r'^---------- tid# \d+', line):
            if current != "":
                current = process + ";" + current
                stacks[current] += 1
            current = ""

        else:
            m3 = re.match(r'^(0x[0-9abcdef]*) *([^ ]*) ([^ ]*) ([^ ]*)', line)
            if m3:
                function = m3.group(2)
                alt = m3.group(1)
                function = re.sub(r'\(.*\)?', '', function)
                if re.match(r'^\[.*\]$', function):
                    function = alt
                if current:
                    current = function + ";" + current
                else:
                    current = function

    if current != "":
        current = process + ";" + current
        stacks[current] += 1

    for k in sorted(stacks.keys()):
        print(f"{k} {stacks[k]}")


if __name__ == '__main__':
    main()
