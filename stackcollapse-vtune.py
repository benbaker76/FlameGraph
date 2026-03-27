#!/usr/bin/env python3
#
# stackcollapse-vtune.py
#
# Parses the CSV file containing a call tree from Intel VTune hotspots
# profiler and produces an output suitable for flamegraph.pl.
#
# USAGE: python3 stackcollapse-vtune.py infile > outfile
#
# AUTHOR: Rohith Bakkannagari

import argparse
import sys
import re


def main():
    parser = argparse.ArgumentParser(
        description='Collapse Intel VTune hotspots CSV into single lines')
    parser.add_argument('infile',
                        help='Input CSV file')
    args = parser.parse_args()

    stack = {}
    row_counter = 0

    try:
        fh = open(args.infile, 'r')
    except IOError as e:
        print(f"Can't read file '{args.infile}' [{e}]", file=sys.stderr)
        sys.exit(1)

    for curr_line in fh:
        row_counter += 1
        # discard first row which typically contains headers
        if row_counter == 1:
            continue
        curr_line = curr_line.rstrip('\n')

        # Remove double quotes
        curr_line = curr_line.replace('"', '')

        # VTune 2013 & 2015 format
        m = re.match(r'(\s*)(.*),(.*),.*,([0-9]*\.?[0-9]+)', curr_line)
        if not m:
            print("Error in regular expression on the current line",
                  file=sys.stderr)
            sys.exit(1)

        dll_name = m.group(3)
        func = dll_name + '!' + m.group(2)
        depth = len(m.group(1))
        self_time = float(m.group(4)) * 1000  # selfTime in msec

        stack[depth] = func
        temp_string = ''
        for i in range(depth):
            if i in stack:
                temp_string += stack[i] + ';'
        temp_string += f"{func} {self_time}"

        if self_time != 0:
            print(temp_string)

    fh.close()


if __name__ == '__main__':
    main()
