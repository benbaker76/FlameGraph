#!/usr/bin/env python3
#
# pkgsplit-perf.py  Split IP samples on package names "/", eg, Java.
#
# This is for the creation of Java package flame graphs. Example steps:
#
# perf record -F 199 -a -- sleep 30; ./jmaps
# perf script | ./pkgsplit-perf.py | ./flamegraph.pl > out.svg
#
# Note that stack traces are not sampled (no -g), as we split Java package
# names into frames rather than stack frames.
#
# Copyright 2017 Netflix, Inc.
# Licensed under the Apache License, Version 2.0 (the "License")
#
# 20-Sep-2016   Brendan Gregg   Created this.

import argparse
import sys
import re


def main():
    parser = argparse.ArgumentParser(
        description='Split IP samples on package names for Java flame graphs')
    parser.add_argument('infile', nargs='?', type=argparse.FileType('r'),
                        default=sys.stdin,
                        help='Input file (default: stdin)')
    parser.add_argument('--include-pid', action='store_true', default=False,
                        help='Include process ID with process name')
    parser.add_argument('--include-tid', action='store_true', default=False,
                        help='Include process & thread ID with process name')
    args = parser.parse_args()

    include_pname = True

    for line in args.infile:
        line = line.rstrip('\n')

        # filter comments
        if line.startswith('#'):
            continue

        # filter idle events
        if re.search(r'xen_hypercall_sched_op|cpu_idle|native_safe_halt', line):
            continue

        # Parse process name and pid/tid
        m = re.match(r'^\s+(\S.+?)\s+(\d+)/*(\d+)*\s.*?:.*:', line)
        if not m:
            continue

        if m.group(3):
            pid, tid = m.group(2), m.group(3)
        else:
            pid, tid = "?", m.group(2)

        if args.include_tid:
            pname = f"{m.group(1)}-{pid}/{tid}"
        elif args.include_pid:
            pname = f"{m.group(1)}-{pid}"
        else:
            pname = m.group(1)

        pname = pname.replace(' ', '_')

        # parse rest of line
        line = re.sub(r'^.*?:.*?:\s+', '', line)
        line = re.sub(r' \(.*?\)$', '', line)
        line = line.rstrip('\n')

        parts = line.split(' ', 1)
        if len(parts) < 2:
            continue
        addr, func = parts[0], parts[1]

        # strip Java's leading "L"
        if func.startswith('L'):
            func = func[1:]

        # replace numbers with X
        func = re.sub(r'[0-9]', 'X', func)

        # colon delimitered -> semicolons
        func = func.replace('/', ';')

        print(f"{pname};{func} 1")


if __name__ == '__main__':
    main()
