#!/usr/bin/env python3
#
# stackcollapse-elfutils  Collapse elfutils stack (eu-stack) backtraces
#
# Parse a list of elfutils backtraces as generated with the poor man's
# profiler:
#
#   for x in $(seq 1 "$nsamples"); do
#      eu-stack -p "$pid" "$@"
#      sleep "$sleeptime"
#   done
#
# Copyright 2014 Gabriel Corona. All rights reserved.
#
# CDDL HEADER START
#
# The contents of this file are subject to the terms of the
# Common Development and Distribution License (the "License").
# You may not use this file except in compliance with the License.
#
# You can obtain a copy of the license at docs/cddl1.txt or
# http://opensource.org/licenses/CDDL-1.0.
# See the License for the specific language governing permissions
# and limitations under the License.
#
# CDDL HEADER END

import argparse
import sys
import re
from collections import defaultdict


def main():
    parser = argparse.ArgumentParser(
        description='Collapse elfutils stack (eu-stack) backtraces')
    parser.add_argument('infile', nargs='?', type=argparse.FileType('r'),
                        default=sys.stdin,
                        help='Input file (default: stdin)')
    parser.add_argument('--pid', action='store_true', default=False,
                        help='Include PID')
    parser.add_argument('--tid', action='store_true', default=False,
                        help='Include TID')
    args = parser.parse_args()

    pid = ""
    tid = ""
    current = ""
    stacks = defaultdict(int)

    def add_current():
        nonlocal current
        if current != "":
            if args.tid:
                current = f"TID={tid};{current}"
            if args.pid:
                current = f"PID={pid};{current}"
            stacks[current] += 1
            current = ""

    for line in args.infile:
        line = line.rstrip('\n')

        m = re.match(r'^PID ([0-9]*)', line)
        if m:
            add_current()
            pid = m.group(1)
            continue

        m = re.match(r'^TID ([0-9]*)', line)
        if m:
            add_current()
            tid = m.group(1)
            continue

        m = re.match(r'^#[0-9]* *0x[0-9a-f]* (.*)', line)
        if m:
            if current == "":
                current = m.group(1)
            else:
                current = f"{m.group(1)};{current}"
            continue

        m = re.match(r'^#[0-9]* *0x[0-9a-f]*', line)
        if m:
            if current == "":
                current = "[unknown]"
            else:
                current = f"[unknown];{current}"

    add_current()

    for k in sorted(stacks.keys()):
        print(f"{k} {stacks[k]}")


if __name__ == '__main__':
    main()
