#!/usr/bin/env python3
#
# files.py  Print file sizes in folded format, for a flame graph.
#
# This helps you understand storage consumed by a file system, by creating
# a flame graph visualization of space consumed. This is basically a Python
# version of the "find" command, which emits in folded format for piping
# into flamegraph.pl.
#
# Copyright (c) 2017 Brendan Gregg.
# Licensed under the Apache License, Version 2.0 (the "License")
#
# 03-Feb-2017   Brendan Gregg   Created this.

import argparse
import os
import sys
import re


def main():
    parser = argparse.ArgumentParser(
        description='Print file sizes in folded format, for a flame graph',
        epilog=('Example:\n'
                '  files.py /Users | flamegraph.pl --hash --countname=bytes > files.svg\n'
                '  files.py --xdev / | flamegraph.pl --hash --countname=bytes > files.svg'),
        formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--xdev', action='store_true', default=False,
                        help='Do not descend directories on other filesystems')
    parser.add_argument('directories', nargs='+',
                        help='Directories to scan')
    args = parser.parse_args()

    filter_xdev = args.xdev
    xdev_id = None

    for directory in args.directories:
        for dirpath, dirnames, filenames in os.walk(directory):
            # Get device id of the current directory
            try:
                dir_stat = os.lstat(dirpath)
            except OSError:
                continue

            if filter_xdev:
                if xdev_id is None:
                    xdev_id = dir_stat.st_dev
                elif dir_stat.st_dev != xdev_id:
                    dirnames.clear()
                    continue

            # Process all entries in the directory
            all_entries = dirnames + filenames
            for name in all_entries:
                full_path = os.path.join(dirpath, name)
                try:
                    stat = os.lstat(full_path)
                except OSError:
                    continue

                size = stat.st_size

                if filter_xdev and stat.st_dev != xdev_id:
                    continue

                # Build path: convert / to ; as delimiter
                path = full_path.replace('/', ';')
                # Replace chars that are not ;.a-zA-Z0-9- with _
                path = re.sub(r'[^;.a-zA-Z0-9\-]', '_', path)
                # Remove leading ;
                path = path.lstrip(';')
                print(f"{path} {size}")


if __name__ == '__main__':
    main()
