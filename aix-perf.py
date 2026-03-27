#!/usr/bin/env python3
#
# aix-perf.py  Poor man's profiler for AIX using /usr/bin/procstack
#
# Usage: aix-perf.py [-u user] -r sample_count -t sleep_time

import argparse
import os
import subprocess
import sys
import time


def main():
    parser = argparse.ArgumentParser(
        description="Poor man's profiler for AIX using /usr/bin/procstack")
    parser.add_argument('-u', '--user', default=None,
                        help='User to filter processes for')
    parser.add_argument('-r', '--samples', type=int, required=True,
                        help='Number of samples to collect')
    parser.add_argument('-t', '--sleep-time', type=float, required=True,
                        help='Sleep time between samples (seconds)')
    args = parser.parse_args()

    for i in range(args.samples):
        if args.user:
            try:
                result = subprocess.run(
                    ['/usr/sysv/bin/ps', '-u', args.user],
                    capture_output=True, text=True)
                output = result.stdout
            except Exception as e:
                print(f"Error running ps: {e}", file=sys.stderr)
                continue
            # Skip the header line
            lines = output.strip().split('\n')
            if len(lines) > 1:
                lines = lines[1:]
            procs = []
            for line in lines:
                parts = line.split()
                if parts:
                    procs.append(parts[0])
        else:
            try:
                procs = [entry for entry in os.listdir('/proc')
                         if entry.isdigit()]
            except OSError as e:
                print(f"Can't open /proc: {e}", file=sys.stderr)
                continue

        for pid in procs:
            try:
                result = subprocess.run(
                    ['/usr/bin/procstack', pid],
                    capture_output=True, text=True,
                    stderr=subprocess.DEVNULL)
                if result.stdout:
                    sys.stdout.write(result.stdout)
            except Exception:
                pass

        time.sleep(args.sleep_time)


if __name__ == '__main__':
    main()
