#!/usr/bin/env python3
#
# stackcollapse-vsprof.py
#
# Parses the CSV file containing a call tree from a visual studio profiler
# and produces an output suitable for flamegraph.pl.
#
# USAGE: python3 stackcollapse-vsprof.py infile > outfile

import argparse
import sys
import re


def massage_function_names(s):
    """Remove whitespace, leading/trailing double quotes."""
    s = s.strip('"')
    s = s.replace(' ', '')
    return s


def parse_integer(s):
    """Parse an integer, stripping commas, periods, spaces, and quotes."""
    s = s.strip('"')
    s = re.sub(r'[., ]', '', s)
    return int(s)


def print_stack_trace(stack, sample):
    stack_trace = ';'.join(stack)
    print(f"{stack_trace} {sample}")


def main():
    parser = argparse.ArgumentParser(
        description='Collapse Visual Studio profiler CSV into single lines')
    parser.add_argument('infile',
                        help='Input CSV file')
    args = parser.parse_args()

    stack = []
    line_number = 0
    previous_samples = 0

    line_parser_rx = re.compile(
        r'^\s*(\d+?),'          # level in the stack
        r'("[^"]+" | [^,]+),'   # function name (beware of spaces)
        r'("[^"]+" | [^,]+),',  # number of samples (beware of locale formatting)
        re.VERBOSE
    )

    try:
        fh = open(args.infile, 'r')
    except IOError as e:
        print(f"Can't read file '{args.infile}' [{e}]", file=sys.stderr)
        sys.exit(1)

    for current_line in fh:
        line_number += 1
        # discard first line which typically contains headers
        if line_number == 1:
            continue
        if re.match(r'^\s*$', current_line):
            continue

        m = line_parser_rx.match(current_line)
        if not m:
            print(f"Error in regular expression at line {line_number} : {current_line}",
                  file=sys.stderr)
            sys.exit(1)

        level = int(m.group(1))
        function = massage_function_names(m.group(2))
        samples = parse_integer(m.group(3))
        stack_len = len(stack)

        if not level:
            continue

        if level > stack_len + 1:
            print(f"Error in stack at line {line_number} : {current_line}",
                  file=sys.stderr)
            sys.exit(1)

        if level <= stack_len:
            print_stack_trace(stack, previous_samples)
            # Remove elements from the end so stack has (level - 1) elements
            to_remove = stack_len - level + 1
            stack = stack[:-to_remove]

        if stack_len >= 1000:
            print(f"Stack overflow at line {line_number}", file=sys.stderr)
            sys.exit(1)

        stack.append(function)
        previous_samples = samples

    print_stack_trace(stack, previous_samples)
    fh.close()


if __name__ == '__main__':
    main()
