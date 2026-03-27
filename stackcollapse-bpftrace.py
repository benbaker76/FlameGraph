#!/usr/bin/env python3
#
# stackcollapse-bpftrace.py  collapse bpftrace samples into single lines.
#
# USAGE ./stackcollapse-bpftrace.py infile > outfile
#
# Copyright 2018 Peter Sanford.  All rights reserved.
#
#  This program is free software; you can redistribute it and/or
#  modify it under the terms of the GNU General Public License
#  as published by the Free Software Foundation; either version 2
#  of the License, or (at your option) any later version.
#
#  This program is distributed in the hope that it will be useful,
#  but WITHOUT ANY WARRANTY; without even the implied warranty of
#  MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#  GNU General Public License for more details.
#
#  You should have received a copy of the GNU General Public License
#  along with this program; if not, write to the Free Software Foundation,
#  Inc., 59 Temple Place - Suite 330, Boston, MA  02111-1307, USA.
#
#  (http://www.gnu.org/copyleft/gpl.html)

import argparse
import sys
import re


def main():
    parser = argparse.ArgumentParser(
        description='Collapse bpftrace samples into single lines')
    parser.add_argument('infile', nargs='?', type=argparse.FileType('r'),
                        default=sys.stdin,
                        help='Input file (default: stdin)')
    args = parser.parse_args()

    stack = []
    in_stack = False

    for line in args.infile:
        line = line.rstrip('\n')

        if not in_stack:
            if line == '@[':
                in_stack = True
            else:
                m = re.match(r'^@\[,\s(.*)\]: (\d+)', line)
                if m:
                    print(f"{m.group(1)} {m.group(2)}")
        else:
            m = re.match(r'^,?\s?(.*)\]: (\d+)', line)
            if m:
                if len(m.group(1)):
                    stack.append(m.group(1))
                print(f"{';'.join(reversed(stack))} {m.group(2)}")
                in_stack = False
                stack = []
            else:
                line = line.lstrip()
                stack.append(line)


if __name__ == '__main__':
    main()
