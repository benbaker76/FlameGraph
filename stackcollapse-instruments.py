#!/usr/bin/env python3
#
# stackcollapse-instruments.py
#
# Parses a file containing a call tree as produced by XCode Instruments
# (Edit > Deep Copy) and produces output suitable for flamegraph.pl.
#
# USAGE: ./stackcollapse-instruments.py infile > outfile

import argparse
import sys
import re


def main():
    parser = argparse.ArgumentParser(
        description='Collapse XCode Instruments call tree into single lines')
    parser.add_argument('infile', nargs='?', type=argparse.FileType('r'),
                        default=sys.stdin,
                        help='Input file (default: stdin)')
    args = parser.parse_args()

    stack = {}
    lines = list(args.infile)

    if not lines:
        return

    # Skip the first line (header), same as Perl's <>; before foreach
    for line in lines[1:]:
        line = line.rstrip('\n')
        m = re.match(
            r'\d+\.\d+ (?:min|s|ms)\s+\d+\.\d+%\s+(\d+(?:\.\d+)?) (min|s|ms)\t \t(\s*)(.*)',
            line)
        if not m:
            print(f"Error: line did not match expected format: {line}",
                  file=sys.stderr)
            sys.exit(1)

        func = m.group(4)
        depth = len(m.group(3))
        stack[depth] = m.group(4)

        for i in range(depth):
            print(stack[i], end=';')

        time_val = float(m.group(1))
        unit = m.group(2)
        if unit == "min":
            time_val *= 60 * 1000
        elif unit == "s":
            time_val *= 1000

        print(f"{func} {time_val:.0f}")


if __name__ == '__main__':
    main()
