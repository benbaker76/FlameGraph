#!/usr/bin/env python3
#
# stackcollapse.py      collapse multiline stacks into single lines.
#
# Parses a multiline stack followed by a number on a separate line, and
# outputs a semicolon separated stack followed by a space and the number.
# If memory addresses (+0xd) are present, they are stripped, and resulting
# identical stacks are collapsed with their counts summed.
#
# USAGE: ./stackcollapse.py [options] infile > outfile
#
# Example input:
#
#  unix`i86_mwait+0xd
#  unix`cpu_idle_mwait+0xf1
#  unix`idle+0x114
#  unix`thread_start+0x8
#  1641
#
# Example output:
#
#  unix`thread_start;unix`idle;unix`cpu_idle_mwait;unix`i86_mwait 1641
#
# Input may contain many stacks, and can be generated using DTrace. The
# first few lines of input are skipped (see --headerlines).
#
# Translated from stackcollapse.pl by Brendan Gregg.

import argparse
import fileinput
import re
import sys
from collections import defaultdict


def main():
    parser = argparse.ArgumentParser(
        description="Collapse multiline stacks into single lines.",
    )
    parser.add_argument("--headerlines", type=int, default=3,
                        help="number of input header lines to skip (default: 3)")
    parser.add_argument("--includeoffset", action="store_true", default=False,
                        help="include function offset (except leafs)")
    parser.add_argument("infile", nargs="*", default=["-"],
                        help="input file(s) (default: stdin)")
    args = parser.parse_args()

    headerlines = args.headerlines
    includeoffset = args.includeoffset
    collapsed = defaultdict(float)
    stack = []
    nr = 0

    count_re = re.compile(r'^\s*(\d+)+$')
    offset_re = re.compile(r'\+[^+]*$')
    cpp_args_re = re.compile(r'(::.*)[(<].*')

    for line in fileinput.input(files=args.infile):
        nr += 1
        if nr <= headerlines:
            continue
        line = line.rstrip('\n')

        m = count_re.match(line)
        if m:
            count = int(m.group(1))
            joined = ";".join(stack)

            # trim leaf offset if these were retained
            if includeoffset:
                joined = offset_re.sub('', joined)

            if joined:
                collapsed[joined] += count
            stack = []
            continue

        if re.match(r'^\s*$', line):
            continue

        frame = line.strip()
        if not includeoffset:
            frame = offset_re.sub('', frame)

        # Remove arguments from C++ function names
        frame = cpp_args_re.sub(r'\1', frame)

        if frame == "":
            frame = "-"

        # Handle inlined functions separated by ->
        inline = []
        for part in frame.split("->"):
            func = part
            # Strip out ; and L included in java stacks
            func = func.replace(";", ":")
            if func.startswith("L"):
                func = func[1:]
            if len(inline) > 0:
                func += "_[i]"  # inlined
            inline.append(func)

        # unshift: prepend to stack (stack is built bottom-up, reversed)
        stack = inline + stack

    for k in sorted(collapsed.keys()):
        print(f"{k} {collapsed[k]:g}")


if __name__ == "__main__":
    main()
