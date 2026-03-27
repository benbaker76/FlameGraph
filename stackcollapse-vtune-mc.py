#!/usr/bin/env python3
#
# stackcollapse-vtune-mc.py
#
# Parses the CSV file containing a call tree from Intel VTune
# memory-consumption profiler and produces an output suitable for flamegraph.pl.
#
# USAGE: python3 stackcollapse-vtune-mc.py [options] infile > outfile
#
# AUTHOR: Rohith Bakkannagari
# 27-Nov-2019  UnpluggedCoder  Forked from stackcollapse-vtune.pl, for
#              memory-consumption flamegraph

import argparse
import sys
import re


def main():
    parser = argparse.ArgumentParser(
        description='Collapse Intel VTune memory-consumption CSV into single lines',
        epilog=('NOTE: The csv file should be exported by `amplxe-cl` tool '
                'with the exact -column parameter:\n'
                '  amplxe-cl -R top-down -call-stack-mode all \\\n'
                '    -column="Allocations:Self","Allocation Size:Self","Module" \\\n'
                '    -report-out allocations.csv -format csv \\\n'
                '    -csv-delimiter comma -r mc_tachyon'),
        formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('infile',
                        help='Input CSV file')
    parser.add_argument('--size', '-s', action='store_true', default=False,
                        help='Accumulate allocation size in bytes instead of allocation counts')
    args = parser.parse_args()

    stack = {}
    row_counter = 0

    try:
        fh = open(args.infile, 'r')
    except IOError as e:
        print(f"Can't read file '{args.infile}' [{e}]", file=sys.stderr)
        sys.exit(1)

    for curr_line in fh:
        # discard warning line
        if row_counter == 0 and curr_line.startswith("war:"):
            continue
        row_counter += 1
        # discard first row which typically contains headers
        if row_counter == 1:
            continue
        curr_line = curr_line.rstrip('\n')

        # Remove double quotes
        curr_line = curr_line.replace('"', '')

        # VTune 2019 format
        # CSV header: Function Stack,Allocation Size:Self,Deallocation Size:Self,Allocations:Self,Module
        m = re.match(
            r'(\s*)(.*?),([0-9]*?\.?[0-9]*?),([0-9]*?\.?[0-9]*?),([0-9]*?\.?[0-9]*?),(.*)',
            curr_line)
        if not m:
            print(f"Error in regular expression on the current line {curr_line}",
                  file=sys.stderr)
            sys.exit(1)

        func = f"{m.group(2)}({m.group(6)})"  # function(module)
        depth = len(m.group(1))
        alloc_bytes = m.group(3)  # allocation size
        allocs = m.group(5)       # allocations

        stack[depth] = func
        temp_string = ''

        if args.size:
            if alloc_bytes == '':
                continue
            for i in range(depth):
                if i in stack:
                    temp_string += stack[i] + ';'
            temp_string += f"{func} {alloc_bytes}"
        else:
            try:
                allocs_val = float(allocs) if allocs else 0
            except ValueError:
                allocs_val = 0
            if allocs_val == 0:
                continue
            for i in range(depth):
                if i in stack:
                    temp_string += stack[i] + ';'
            temp_string += f"{func} {allocs}"

        print(temp_string)

    fh.close()


if __name__ == '__main__':
    main()
