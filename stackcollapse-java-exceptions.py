#!/usr/bin/env python3
#
# stackcollapse-java-exceptions.py  collapse java exceptions (found in logs)
# into single lines.
#
# Parses Java error stacks found in a log file and outputs them as
# single lines, with methods separated by semicolons, and then a space and an
# occurrence count. Inspired by stackcollapse-jstack.pl except that it does
# not act as a performance profiler.
#
# It can be useful if a Java process dumps a lot of different stacks in its logs
# and you want to quickly identify the biggest culprits.
#
# USAGE: ./stackcollapse-java-exceptions.py infile > outfile
#
# Copyright 2018 Paul de Verdiere. All rights reserved.

import argparse
import sys
import re
from collections import defaultdict


def main():
    parser = argparse.ArgumentParser(
        description='Collapse Java exception stacks into single lines')
    parser.add_argument('infile', nargs='?', type=argparse.FileType('r'),
                        default=sys.stdin,
                        help='Input file (default: stdin)')
    parser.add_argument('--shorten-pkgs', action='store_true', default=False,
                        help='Shorten package names')
    parser.add_argument('--no-pkgs', action='store_true', default=False,
                        help='Suppress package names (makes SVG much more readable)')
    args = parser.parse_args()

    collapsed = defaultdict(int)
    stack = []

    for line in args.infile:
        line = line.rstrip('\n')

        m = re.match(r'^\s*at ([^\(]*)', line)
        if m:
            func = m.group(1)
            if args.shorten_pkgs or args.no_pkgs:
                m2 = re.match(r'(.*\.)([^.]+\.[^.]+)$', func)
                if m2:
                    pkgs = m2.group(1)
                    cls_func = m2.group(2)
                    # Shorten each package component to first char
                    pkgs = re.sub(r'(\w)\w*', r'\1', pkgs)
                    func = cls_func if args.no_pkgs else pkgs + cls_func
            stack.insert(0, func)
        elif stack:
            if re.search(r'waiting on', line):
                continue
            if stack:
                collapsed[';'.join(stack)] += 1
            stack = []

    if stack:
        collapsed[';'.join(stack)] += 1

    for k in sorted(collapsed.keys()):
        print(f"{k} {collapsed[k]}")


if __name__ == '__main__':
    main()
