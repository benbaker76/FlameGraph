#!/usr/bin/env python3
#
# stackcollapse-faulthandler  Collapse Python faulthandler backtraces
#
# Parse a list of Python faulthandler backtraces as generated with
# faulthandler.dump_traceback_later.
#
# Copyright 2014 Gabriel Corona. All rights reserved.
# Copyright 2017 Jonathan Kolb. All rights reserved.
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
        description='Collapse Python faulthandler backtraces')
    parser.add_argument('infile', nargs='?', type=argparse.FileType('r'),
                        default=sys.stdin,
                        help='Input file (default: stdin)')
    args = parser.parse_args()

    current = ""
    stacks = defaultdict(int)

    for line in args.infile:
        line = line.rstrip('\n')

        if re.match(r'^Thread', line):
            current = ""
        elif re.match(r'^  File "([^"]*)", line ([0-9]*) in (.*)', line):
            m = re.match(r'^  File "([^"]*)", line ([0-9]*) in (.*)', line)
            function = f"{m.group(1)}:{m.group(2)}:{m.group(3)}"
            if current == "":
                current = function
            else:
                current = function + ";" + current
        elif current != "":
            stacks[current] += 1
            current = ""

    if current != "":
        stacks[current] += 1

    for k in sorted(stacks.keys()):
        print(f"{k} {stacks[k]}")


if __name__ == '__main__':
    main()
