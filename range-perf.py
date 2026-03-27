#!/usr/bin/env python3
#
# range-perf  Extract a time range from Linux "perf script" output.
#
# USAGE EXAMPLE:
#
# perf record -F 100 -a -- sleep 60
# perf script | ./range-perf.py 10 20       # range 10 to 20 seconds only
# perf script | ./range-perf.py 0 0.5       # first half second only
#
# Copyright 2017 Netflix, Inc.
# Licensed under the Apache License, Version 2.0 (the "License")
#
# 21-Feb-2017   Brendan Gregg   Created this.

import argparse
import sys
import re
import math


def main():
    parser = argparse.ArgumentParser(
        description='Extract a time range from Linux "perf script" output')
    parser.add_argument('min_seconds', type=float,
                        help='Minimum seconds')
    parser.add_argument('max_seconds', type=float,
                        help='Maximum seconds')
    parser.add_argument('--timeraw', action='store_true', default=False,
                        help='Use raw timestamps from perf')
    parser.add_argument('--timezerosecs', action='store_true', default=False,
                        help='Time starts at 0 secs, but keep offset from perf')
    args = parser.parse_args()

    begin = args.min_seconds
    end = args.max_seconds

    event_regexp = re.compile(r' +([0-9\.]+): *\S* *(\S+):')

    start = 0.0
    ok = False

    for line in sys.stdin:
        if line.startswith('#'):
            continue

        m = event_regexp.search(line)
        if m:
            ts = float(m.group(1))
            if start == 0.0:
                start = ts

            if args.timezerosecs:
                time_val = ts - math.floor(start)
            elif not args.timeraw:
                time_val = ts - start
            else:
                time_val = ts

            if time_val >= begin:
                ok = True
            # assume samples are in time order
            if time_val > end:
                sys.exit(0)

        if ok:
            sys.stdout.write(line)


if __name__ == '__main__':
    main()
