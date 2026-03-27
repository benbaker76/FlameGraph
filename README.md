# FlameGraph-Python

Python port of Brendan Gregg's [FlameGraph](https://github.com/brendangregg/FlameGraph) toolkit — generates interactive SVG flame graphs from folded stack traces.

All Perl scripts have been faithfully translated to Python 3 with identical output.

Main Website: http://www.brendangregg.com/flamegraphs.html

Example (click to zoom):

[![Example](http://www.brendangregg.com/FlameGraphs/cpu-bash-flamegraph.svg)](http://www.brendangregg.com/FlameGraphs/cpu-bash-flamegraph.svg)

Click a box to zoom the Flame Graph to this stack frame only.
To search and highlight all stack frames matching a regular expression, click the _search_ button in the upper right corner or press Ctrl-F.
By default, search is case sensitive, but this can be toggled by pressing Ctrl-I or by clicking the _ic_ button in the upper right corner.

## Why Python?

The original FlameGraph tools are written in Perl. This is a complete Python 3 port for environments where Python is more convenient than Perl. All scripts produce identical output to their Perl counterparts.

## Requirements

- Python 3.6+
- No external dependencies

## Quick Start

Flame graphs can be created in three steps:

### 1. Capture stacks

Stack samples can be captured using Linux perf\_events, FreeBSD pmcstat (hwpmc), DTrace, SystemTap, and many other profilers. See the stackcollapse-\* converters.

**Linux perf\_events:**
```bash
# perf record -F 99 -a -g -- sleep 60
# perf script > out.perf
```

**DTrace:**
```bash
# dtrace -x stackframes=100 -n 'profile-997 /arg0/ { @[stack()] = count(); } tick-60s { exit(0); }' -o out.kern_stacks
```

### 2. Fold stacks

Use the stackcollapse programs to fold stack samples into single lines:

```bash
# For Linux perf_events:
python3 stackcollapse-perf.py out.perf > out.folded

# For DTrace:
python3 stackcollapse.py out.kern_stacks > out.kern_folded
```

The output looks like this:
```
unix`_sys_sysenter_post_swapgs 1401
unix`_sys_sysenter_post_swapgs;genunix`close 5
unix`_sys_sysenter_post_swapgs;genunix`close;genunix`closeandsetf 85
```

### 3. Generate flame graph

```bash
python3 flamegraph.py out.kern_folded > kernel.svg
```

An advantage of having the folded input file is that you can use grep for functions of interest:

```bash
grep cpuid out.kern_folded | python3 flamegraph.py > cpuid.svg
```

## Included Scripts

### Stack Collapser Scripts

| Script | Input Format |
|--------|-------------|
| `stackcollapse.py` | DTrace stacks |
| `stackcollapse-perf.py` | Linux perf\_events `perf script` output |
| `stackcollapse-pmc.py` | FreeBSD pmcstat -G stacks |
| `stackcollapse-stap.py` | SystemTap stacks |
| `stackcollapse-instruments.py` | XCode Instruments |
| `stackcollapse-vtune.py` | Intel VTune profiles |
| `stackcollapse-vtune-mc.py` | Intel VTune multi-column profiles |
| `stackcollapse-jstack.py` | Java jstack(1) output |
| `stackcollapse-gdb.py` | gdb(1) stacks |
| `stackcollapse-go.py` | Golang pprof stacks |
| `stackcollapse-vsprof.py` | Microsoft Visual Studio profiles |
| `stackcollapse-wcp.py` | wallClockProfiler output |
| `stackcollapse-ibmjava.py` | IBM Java javacore thread dumps |
| `stackcollapse-aix.py` | AIX stacks |
| `stackcollapse-bpftrace.py` | bpftrace stacks |
| `stackcollapse-elfutils.py` | elfutils eu-stack stacks |
| `stackcollapse-faulthandler.py` | Python faulthandler stacks |
| `stackcollapse-java-exceptions.py` | Java exception stacks |
| `stackcollapse-recursive.py` | Remove recursive frames from folded stacks |

### Utility Scripts

| Script | Description |
|--------|-------------|
| `flamegraph.py` | Generate interactive SVG flame graph |
| `difffolded.py` | Differential flame graph from two folded stack files |
| `pkgsplit-perf.py` | Split perf output by package |
| `range-perf.py` | Filter perf output by time range |
| `files.py` | Extract unique filenames from folded stacks |
| `aix-perf.py` | Process AIX perf data |

## flamegraph.py Options

```
USAGE: python3 flamegraph.py [options] infile > outfile.svg

    --title TEXT     # change title text
    --subtitle TEXT  # second level title (optional)
    --width NUM      # width of image (default 1200)
    --height NUM     # height of each frame (default 16)
    --minwidth NUM   # omit smaller functions (default 0.1 pixels)
    --fonttype FONT  # font type (default "Verdana")
    --fontsize NUM   # font size (default 12)
    --countname TEXT # count type label (default "samples")
    --nametype TEXT  # name type label (default "Function:")
    --colors PALETTE # set color palette. choices are: hot (default), mem,
                     # io, wakeup, chain, java, js, perl, red, green, blue,
                     # aqua, yellow, purple, orange
    --bgcolors COLOR # set background colors. gradient choices are yellow
                     # (default), blue, green, grey; flat colors use "#rrggbb"
    --hash           # colors are keyed by function name hash
    --cp             # use consistent palette (palette.map)
    --reverse        # generate stack-reversed flame graph
    --inverted       # icicle graph
    --flamechart     # produce a flame chart (sort by time, do not merge stacks)
    --negate         # switch differential hues (blue<->red)
    --notes TEXT     # add notes comment in SVG (for debugging)
    --help           # this message

    eg,
    python3 flamegraph.py --title="Flame Graph: malloc()" trace.txt > graph.svg
```

### Color Palettes

`hot`, `mem`, `io`, `java`, `js`, `perl`, `wakeup`, `chain`, `red`, `green`, `blue`, `yellow`, `purple`, `aqua`, `orange`

## Consistent Palette

If you use the `--cp` option, it will use the selected colors and randomly
generate the palette like normal. Any future flamegraphs created using the `--cp`
option will use the same palette map. Any new symbols from future flamegraphs
will have their colors randomly generated using the selected colors.

If you don't like the palette, just delete the `palette.map` file.

Example:
```bash
cat working.folded | python3 flamegraph.py --cp > working.svg
cat broken.folded | python3 flamegraph.py --cp --colors mem > broken.svg
```

## Differential Flame Graphs

Use `difffolded.py` to generate differential flame graphs from two profiles:

```bash
python3 difffolded.py before.folded after.folded | python3 flamegraph.py > diff.svg
```

## Credits

- Original Perl implementation: [Brendan Gregg](https://github.com/brendangregg/FlameGraph)
- Licensed under CDDL 1.0 (same as original)
