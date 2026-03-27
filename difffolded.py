#!/usr/bin/env python3
#
# difffolded.py     diff two folded stack files. Use this for generating
#                   flame graph differentials.
#
# USAGE: ./difffolded.py [-hns] folded1 folded2 | ./flamegraph.py > diff2.svg
#
# The flamegraph will be colored based on higher samples (red) and smaller
# samples (blue). The frame widths will be based on the 2nd folded file.
# This might be confusing if stack frames disappear entirely; it will make
# the most sense to ALSO create a differential based on the 1st file widths,
# while switching the hues; eg:
#
#  ./difffolded.py folded2 folded1 | ./flamegraph.py --negate > diff1.svg
#
# Here's what they mean when comparing a before and after profile:
#
# diff1.svg: widths show the before profile, colored by what WILL happen
# diff2.svg: widths show the after profile, colored by what DID happen
#
# Translated from difffolded.pl by Brendan Gregg.

import argparse
import re
import sys
from collections import defaultdict


def main():
    parser = argparse.ArgumentParser(
        description="Diff two folded stack files for generating flame graph differentials.",
        epilog=(
            "See stackcollapse scripts for generating folded files.\n"
            "Also consider flipping the files and hues to highlight reduced paths:\n"
            "  difffolded.py folded2 folded1 | flamegraph.py --negate > diff1.svg"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("-n", "--normalize", action="store_true",
                        help="normalize sample counts")
    parser.add_argument("-s", "--striphex", action="store_true",
                        help="strip hex numbers (addresses)")
    parser.add_argument("folded1", help="first folded stack file")
    parser.add_argument("folded2", help="second folded stack file")
    args = parser.parse_args()

    folded = defaultdict(lambda: {1: 0, 2: 0})
    total1 = 0
    total2 = 0

    line_re = re.compile(r'^(.*)\s+?(\d+(?:\.\d*)?)$')
    hex_re = re.compile(r'0x[0-9a-fA-F]+')

    # Read file 1
    try:
        with open(args.folded1, 'r') as f:
            for line in f:
                line = line.rstrip('\n')
                m = line_re.match(line)
                if not m:
                    continue
                stack = m.group(1)
                count = float(m.group(2))
                if args.striphex:
                    stack = hex_re.sub('0x...', stack)
                folded[stack][1] += count
                total1 += count
    except IOError:
        print(f"ERROR: Can't read {args.folded1}", file=sys.stderr)
        sys.exit(1)

    # Read file 2
    try:
        with open(args.folded2, 'r') as f:
            for line in f:
                line = line.rstrip('\n')
                m = line_re.match(line)
                if not m:
                    continue
                stack = m.group(1)
                count = float(m.group(2))
                if args.striphex:
                    stack = hex_re.sub('0x...', stack)
                folded[stack][2] += count
                total2 += count
    except IOError:
        print(f"ERROR: Can't read {args.folded2}", file=sys.stderr)
        sys.exit(1)

    # Output
    for stack in sorted(folded.keys()):
        v1 = folded[stack][1]
        v2 = folded[stack][2]
        if args.normalize and total1 != total2:
            v1 = int(v1 * total2 / total1)
        print(f"{stack} {v1} {v2}")


if __name__ == "__main__":
    main()
