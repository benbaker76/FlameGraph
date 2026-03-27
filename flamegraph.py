#!/usr/bin/env python3
#
# flamegraph.py      flame stack grapher (Python port of flamegraph.pl).
#
# This takes stack samples and renders a call graph, allowing hot functions
# and codepaths to be quickly identified.  Stack samples can be generated using
# tools such as DTrace, perf, SystemTap, and Instruments.
#
# USAGE: ./flamegraph.py [options] input.txt > graph.svg
#
#        grep funcA input.txt | ./flamegraph.py [options] > graph.svg
#
# The input is stack frames and sample counts formatted as single lines.  Each
# frame in the stack is semicolon separated, with a space and count at the end
# of the line.
#
# Original flamegraph.pl:
#   Copyright 2016 Netflix, Inc.
#   Copyright 2011 Joyent, Inc.  All rights reserved.
#   Copyright 2011 Brendan Gregg.  All rights reserved.
#   CDDL licensed.

import argparse
import math
import os
import random
import re
import sys


# ---------------------------------------------------------------------------
# SVG builder
# ---------------------------------------------------------------------------

class SVG:
    def __init__(self):
        self._svg = ""

    def header(self, w, h, encoding=None, notestext=""):
        enc_attr = ""
        if encoding:
            enc_attr = f' encoding="{encoding}"'
        self._svg += (
            f'<?xml version="1.0"{enc_attr} standalone="no"?>\n'
            '<!DOCTYPE svg PUBLIC "-//W3C//DTD SVG 1.1//EN" '
            '"http://www.w3.org/Graphics/SVG/1.1/DTD/svg11.dtd">\n'
            f'<svg version="1.1" width="{w}" height="{h}" onload="init(evt)" '
            f'viewBox="0 0 {w} {h}" xmlns="http://www.w3.org/2000/svg" '
            'xmlns:xlink="http://www.w3.org/1999/xlink">\n'
            '<!-- Flame graph stack visualization. See '
            'https://github.com/brendangregg/FlameGraph for latest version, '
            'and http://www.brendangregg.com/flamegraphs.html for examples. -->\n'
            f'<!-- NOTES: {notestext} -->\n'
        )

    def include(self, content):
        self._svg += content

    @staticmethod
    def color_allocate(r, g, b):
        return f"rgb({r},{g},{b})"

    def group_start(self, attr):
        g_attrs = []
        for key in ("id", "class"):
            if key in attr:
                g_attrs.append(f'{key}="{attr[key]}"')
        if "g_extra" in attr:
            g_attrs.append(attr["g_extra"])

        if "href" in attr and attr["href"]:
            a_attrs = []
            a_attrs.append(f'xlink:href="{attr["href"]}"')
            target = attr.get("target", "_top")
            a_attrs.append(f'target="{target}"')
            if "a_extra" in attr:
                a_attrs.append(attr["a_extra"])
            self._svg += '<a {}>\n'.format(" ".join(a_attrs + g_attrs))
        else:
            self._svg += '<g {}>\n'.format(" ".join(g_attrs))

        if "title" in attr and attr["title"]:
            self._svg += f'<title>{attr["title"]}</title>'

    def group_end(self, attr=None):
        if attr and attr.get("href"):
            self._svg += '</a>\n'
        else:
            self._svg += '</g>\n'

    def filled_rectangle(self, x1, y1, x2, y2, fill, extra=""):
        x1f = f"{x1:.1f}"
        y1f = f"{y1:.1f}"
        w = f"{x2 - x1:.1f}"
        h = f"{y2 - y1:.1f}"
        self._svg += (
            f'<rect x="{x1f}" y="{y1f}" width="{w}" height="{h}" '
            f'fill="{fill}" {extra} />\n'
        )

    def string_ttf(self, id_attr, x, y, string, extra=""):
        xf = f"{x:.2f}"
        id_str = f'id="{id_attr}"' if id_attr else ""
        self._svg += f'<text {id_str} x="{xf}" y="{y}" {extra}>{string}</text>\n'

    def svg(self):
        return self._svg + "</svg>\n"


# ---------------------------------------------------------------------------
# Color helpers
# ---------------------------------------------------------------------------

def namehash(name):
    """Generate a vector hash for the name string, weighting early over
    later characters.  Picks the same colors for function names across
    different flame graphs."""
    vector = 0.0
    weight = 1.0
    max_val = 1.0
    mod = 10
    # if module name present, trunc to 1st char
    name = re.sub(r'.(.*?)`', '', name)
    for c in name:
        i = ord(c) % mod
        vector += (i / (mod - 1)) * weight
        max_val += 1 * weight
        weight *= 0.70
        mod += 1
        if mod > 12:
            break
    return 1 - vector / max_val


def sum_namehash(name):
    """Perl unpack("%32W*", $name) equivalent -- sum of ordinal values."""
    return sum(ord(c) for c in name)


def random_namehash(name):
    """Deterministic pseudo-random hash based on the name string."""
    h = sum_namehash(name)
    random.seed(h)
    return random.random()


def color(color_type, use_hash, name, use_rand=False):
    if use_hash:
        v1 = namehash(name)
        v2 = v3 = namehash(name[::-1])
    elif use_rand:
        v1 = random.random()
        v2 = random.random()
        v3 = random.random()
    else:
        v1 = random_namehash(name)
        v2 = random_namehash(name)
        v3 = random_namehash(name)

    ctype = color_type

    # theme palettes
    if ctype == "hot":
        r = 205 + int(50 * v3)
        g = int(230 * v1)
        b = int(55 * v2)
        return f"rgb({r},{g},{b})"
    if ctype == "mem":
        r = 0
        g = 190 + int(50 * v2)
        b = int(210 * v1)
        return f"rgb({r},{g},{b})"
    if ctype == "io":
        r = 80 + int(60 * v1)
        g = r
        b = 190 + int(55 * v2)
        return f"rgb({r},{g},{b})"

    # multi palettes -- these mutate ctype then fall through
    if ctype == "java":
        if re.search(r'_\[j\]$', name):
            ctype = "green"
        elif re.search(r'_\[i\]$', name):
            ctype = "aqua"
        elif re.search(r'^L?(java|javax|jdk|net|org|com|io|sun)/', name):
            ctype = "green"
        elif ':::' in name:
            ctype = "green"
        elif '::' in name:
            ctype = "yellow"
        elif re.search(r'_\[k\]$', name):
            ctype = "orange"
        else:
            ctype = "red"

    if ctype == "perl":
        if '::' in name:
            ctype = "yellow"
        elif re.search(r'Perl', name) or re.search(r'\.pl', name):
            ctype = "green"
        elif re.search(r'_\[k\]$', name):
            ctype = "orange"
        else:
            ctype = "red"

    if ctype == "js":
        if re.search(r'_\[j\]$', name):
            if '/' in name:
                ctype = "green"
            else:
                ctype = "aqua"
        elif '::' in name:
            ctype = "yellow"
        elif re.search(r'/.*\.js', name):
            ctype = "green"
        elif ':' in name:
            ctype = "aqua"
        elif re.search(r'^ $', name):
            ctype = "green"
        elif re.search(r'_\[k\]', name):
            ctype = "orange"
        else:
            ctype = "red"

    if ctype == "wakeup":
        ctype = "aqua"

    if ctype == "chain":
        if re.search(r'_\[w\]', name):
            ctype = "aqua"
        else:
            ctype = "blue"

    # color palettes
    if ctype == "red":
        r = 200 + int(55 * v1)
        x = 50 + int(80 * v1)
        return f"rgb({r},{x},{x})"
    if ctype == "green":
        g = 200 + int(55 * v1)
        x = 50 + int(60 * v1)
        return f"rgb({x},{g},{x})"
    if ctype == "blue":
        b = 205 + int(50 * v1)
        x = 80 + int(60 * v1)
        return f"rgb({x},{x},{b})"
    if ctype == "yellow":
        x = 175 + int(55 * v1)
        b = 50 + int(20 * v1)
        return f"rgb({x},{x},{b})"
    if ctype == "purple":
        x = 190 + int(65 * v1)
        g = 80 + int(60 * v1)
        return f"rgb({x},{g},{x})"
    if ctype == "aqua":
        r = 50 + int(60 * v1)
        g = 165 + int(55 * v1)
        b = 165 + int(55 * v1)
        return f"rgb({r},{g},{b})"
    if ctype == "orange":
        r = 190 + int(65 * v1)
        g = 90 + int(65 * v1)
        return f"rgb({r},{g},0)"

    return "rgb(0,0,0)"


def color_scale(value, max_val, negate):
    r, g, b = 255, 255, 255
    if negate:
        value = -value
    if value > 0:
        g = b = int(210 * (max_val - value) / max_val)
    elif value < 0:
        r = g = int(210 * (max_val + value) / max_val)
    return f"rgb({r},{g},{b})"


def color_map(palette_map, colors_name, use_hash, func, use_rand=False):
    if func not in palette_map:
        palette_map[func] = color(colors_name, use_hash, func, use_rand)
    return palette_map[func]


def write_palette(palette_map, pal_file):
    with open(pal_file, "w") as fh:
        for key in sorted(palette_map.keys()):
            fh.write(f"{key}->{palette_map[key]}\n")


def read_palette(palette_map, pal_file):
    if os.path.exists(pal_file):
        with open(pal_file) as fh:
            for line in fh:
                line = line.rstrip("\n")
                key, value = line.split("->", 1)
                palette_map[key] = value


# ---------------------------------------------------------------------------
# Commas helper (Perl-style number formatting)
# ---------------------------------------------------------------------------

def add_commas(n_str):
    """Add commas to an integer string, e.g. '1234567' -> '1,234,567'."""
    negative = n_str.startswith("-")
    if negative:
        n_str = n_str[1:]
    result = ""
    while len(n_str) > 3:
        result = "," + n_str[-3:] + result
        n_str = n_str[:-3]
    result = n_str + result
    if negative:
        result = "-" + result
    return result


# ---------------------------------------------------------------------------
# flow() -- merges two stacks
# ---------------------------------------------------------------------------

def flow(last, this, v, d, node_dict, tmp_dict):
    len_a = len(last) - 1
    len_b = len(this) - 1

    i = 0
    while i <= len_a:
        if i > len_b:
            break
        if last[i] != this[i]:
            break
        i += 1
    len_same = i

    for i in range(len_a, len_same - 1, -1):
        k = f"{last[i]};{i}"
        key = f"{k};{v}"
        if k in tmp_dict:
            node_dict.setdefault(key, {})
            node_dict[key]["stime"] = tmp_dict[k]["stime"]
            if "delta" in tmp_dict[k]:
                node_dict[key]["delta"] = tmp_dict[k]["delta"]
            del tmp_dict[k]

    for i in range(len_same, len_b + 1):
        k = f"{this[i]};{i}"
        tmp_dict.setdefault(k, {})
        tmp_dict[k]["stime"] = v
        if d is not None:
            tmp_dict[k].setdefault("delta", 0)
            tmp_dict[k]["delta"] += d if i == len_b else 0

    return this


# ---------------------------------------------------------------------------
# Embedded JavaScript for interactive SVG
# ---------------------------------------------------------------------------

def js_code(nametype, fontsize, fontwidth, xpad, inverted, searchcolor):
    return f"""\
<script type="text/ecmascript">
<![CDATA[
\t"use strict";
\tvar details, searchbtn, unzoombtn, matchedtxt, svg, searching, currentSearchTerm, ignorecase, ignorecaseBtn;
\tfunction init(evt) {{
\t\tdetails = document.getElementById("details").firstChild;
\t\tsearchbtn = document.getElementById("search");
\t\tignorecaseBtn = document.getElementById("ignorecase");
\t\tunzoombtn = document.getElementById("unzoom");
\t\tmatchedtxt = document.getElementById("matched");
\t\tsvg = document.getElementsByTagName("svg")[0];
\t\tsearching = 0;
\t\tcurrentSearchTerm = null;

\t\t// use GET parameters to restore a flamegraphs state.
\t\tvar params = get_params();
\t\tif (params.x && params.y)
\t\t\tzoom(find_group(document.querySelector('[x="' + params.x + '"][y="' + params.y + '"]')));
                if (params.s) search(params.s);
\t}}

\t// event listeners
\twindow.addEventListener("click", function(e) {{
\t\tvar target = find_group(e.target);
\t\tif (target) {{
\t\t\tif (target.nodeName == "a") {{
\t\t\t\tif (e.ctrlKey === false) return;
\t\t\t\te.preventDefault();
\t\t\t}}
\t\t\tif (target.classList.contains("parent")) unzoom(true);
\t\t\tzoom(target);
\t\t\tif (!document.querySelector('.parent')) {{
\t\t\t\t// we have basically done a clearzoom so clear the url
\t\t\t\tvar params = get_params();
\t\t\t\tif (params.x) delete params.x;
\t\t\t\tif (params.y) delete params.y;
\t\t\t\thistory.replaceState(null, null, parse_params(params));
\t\t\t\tunzoombtn.classList.add("hide");
\t\t\t\treturn;
\t\t\t}}

\t\t\t// set parameters for zoom state
\t\t\tvar el = target.querySelector("rect");
\t\t\tif (el && el.attributes && el.attributes.y && el.attributes._orig_x) {{
\t\t\t\tvar params = get_params()
\t\t\t\tparams.x = el.attributes._orig_x.value;
\t\t\t\tparams.y = el.attributes.y.value;
\t\t\t\thistory.replaceState(null, null, parse_params(params));
\t\t\t}}
\t\t}}
\t\telse if (e.target.id == "unzoom") clearzoom();
\t\telse if (e.target.id == "search") search_prompt();
\t\telse if (e.target.id == "ignorecase") toggle_ignorecase();
\t}}, false)

\t// mouse-over for info
\t// show
\twindow.addEventListener("mouseover", function(e) {{
\t\tvar target = find_group(e.target);
\t\tif (target) details.nodeValue = "{nametype} " + g_to_text(target);
\t}}, false)

\t// clear
\twindow.addEventListener("mouseout", function(e) {{
\t\tvar target = find_group(e.target);
\t\tif (target) details.nodeValue = ' ';
\t}}, false)

\t// ctrl-F for search
\t// ctrl-I to toggle case-sensitive search
\twindow.addEventListener("keydown",function (e) {{
\t\tif (e.keyCode === 114 || (e.ctrlKey && e.keyCode === 70)) {{
\t\t\te.preventDefault();
\t\t\tsearch_prompt();
\t\t}}
\t\telse if (e.ctrlKey && e.keyCode === 73) {{
\t\t\te.preventDefault();
\t\t\ttoggle_ignorecase();
\t\t}}
\t}}, false)

\t// functions
\tfunction get_params() {{
\t\tvar params = {{}};
\t\tvar paramsarr = window.location.search.substr(1).split('&');
\t\tfor (var i = 0; i < paramsarr.length; ++i) {{
\t\t\tvar tmp = paramsarr[i].split("=");
\t\t\tif (!tmp[0] || !tmp[1]) continue;
\t\t\tparams[tmp[0]]  = decodeURIComponent(tmp[1]);
\t\t}}
\t\treturn params;
\t}}
\tfunction parse_params(params) {{
\t\tvar uri = "?";
\t\tfor (var key in params) {{
\t\t\turi += key + '=' + encodeURIComponent(params[key]) + '&';
\t\t}}
\t\tif (uri.slice(-1) == "&")
\t\t\turi = uri.substring(0, uri.length - 1);
\t\tif (uri == '?')
\t\t\turi = window.location.href.split('?')[0];
\t\treturn uri;
\t}}
\tfunction find_child(node, selector) {{
\t\tvar children = node.querySelectorAll(selector);
\t\tif (children.length) return children[0];
\t}}
\tfunction find_group(node) {{
\t\tvar parent = node.parentElement;
\t\tif (!parent) return;
\t\tif (parent.id == "frames") return node;
\t\treturn find_group(parent);
\t}}
\tfunction orig_save(e, attr, val) {{
\t\tif (e.attributes["_orig_" + attr] != undefined) return;
\t\tif (e.attributes[attr] == undefined) return;
\t\tif (val == undefined) val = e.attributes[attr].value;
\t\te.setAttribute("_orig_" + attr, val);
\t}}
\tfunction orig_load(e, attr) {{
\t\tif (e.attributes["_orig_"+attr] == undefined) return;
\t\te.attributes[attr].value = e.attributes["_orig_" + attr].value;
\t\te.removeAttribute("_orig_"+attr);
\t}}
\tfunction g_to_text(e) {{
\t\tvar text = find_child(e, "title").firstChild.nodeValue;
\t\treturn (text)
\t}}
\tfunction g_to_func(e) {{
\t\tvar func = g_to_text(e);
\t\t// if there's any manipulation we want to do to the function
\t\t// name before it's searched, do it here before returning.
\t\treturn (func);
\t}}
\tfunction update_text(e) {{
\t\tvar r = find_child(e, "rect");
\t\tvar t = find_child(e, "text");
\t\tvar w = parseFloat(r.attributes.width.value) -3;
\t\tvar txt = find_child(e, "title").textContent.replace(/\\([^(]*\\)$/,"");
\t\tt.attributes.x.value = parseFloat(r.attributes.x.value) + 3;

\t\t// Smaller than this size won't fit anything
\t\tif (w < 2 * {fontsize} * {fontwidth}) {{
\t\t\tt.textContent = "";
\t\t\treturn;
\t\t}}

\t\tt.textContent = txt;
\t\tvar sl = t.getSubStringLength(0, txt.length);
\t\t// check if only whitespace or if we can fit the entire string into width w
\t\tif (/^ *$/.test(txt) || sl < w)
\t\t\treturn;

\t\t// this isn't perfect, but gives a good starting point
\t\t// and avoids calling getSubStringLength too often
\t\tvar start = Math.floor((w/sl) * txt.length);
\t\tfor (var x = start; x > 0; x = x-2) {{
\t\t\tif (t.getSubStringLength(0, x + 2) <= w) {{
\t\t\t\tt.textContent = txt.substring(0, x) + "..";
\t\t\t\treturn;
\t\t\t}}
\t\t}}
\t\tt.textContent = "";
\t}}

\t// zoom
\tfunction zoom_reset(e) {{
\t\tif (e.attributes != undefined) {{
\t\t\torig_load(e, "x");
\t\t\torig_load(e, "width");
\t\t}}
\t\tif (e.childNodes == undefined) return;
\t\tfor (var i = 0, c = e.childNodes; i < c.length; i++) {{
\t\t\tzoom_reset(c[i]);
\t\t}}
\t}}
\tfunction zoom_child(e, x, ratio) {{
\t\tif (e.attributes != undefined) {{
\t\t\tif (e.attributes.x != undefined) {{
\t\t\t\torig_save(e, "x");
\t\t\t\te.attributes.x.value = (parseFloat(e.attributes.x.value) - x - {xpad}) * ratio + {xpad};
\t\t\t\tif (e.tagName == "text")
\t\t\t\t\te.attributes.x.value = find_child(e.parentNode, "rect[x]").attributes.x.value + 3;
\t\t\t}}
\t\t\tif (e.attributes.width != undefined) {{
\t\t\t\torig_save(e, "width");
\t\t\t\te.attributes.width.value = parseFloat(e.attributes.width.value) * ratio;
\t\t\t}}
\t\t}}

\t\tif (e.childNodes == undefined) return;
\t\tfor (var i = 0, c = e.childNodes; i < c.length; i++) {{
\t\t\tzoom_child(c[i], x - {xpad}, ratio);
\t\t}}
\t}}
\tfunction zoom_parent(e) {{
\t\tif (e.attributes) {{
\t\t\tif (e.attributes.x != undefined) {{
\t\t\t\torig_save(e, "x");
\t\t\t\te.attributes.x.value = {xpad};
\t\t\t}}
\t\t\tif (e.attributes.width != undefined) {{
\t\t\t\torig_save(e, "width");
\t\t\t\te.attributes.width.value = parseInt(svg.width.baseVal.value) - ({xpad} * 2);
\t\t\t}}
\t\t}}
\t\tif (e.childNodes == undefined) return;
\t\tfor (var i = 0, c = e.childNodes; i < c.length; i++) {{
\t\t\tzoom_parent(c[i]);
\t\t}}
\t}}
\tfunction zoom(node) {{
\t\tvar attr = find_child(node, "rect").attributes;
\t\tvar width = parseFloat(attr.width.value);
\t\tvar xmin = parseFloat(attr.x.value);
\t\tvar xmax = parseFloat(xmin + width);
\t\tvar ymin = parseFloat(attr.y.value);
\t\tvar ratio = (svg.width.baseVal.value - 2 * {xpad}) / width;

\t\t// XXX: Workaround for JavaScript float issues (fix me)
\t\tvar fudge = 0.0001;

\t\tunzoombtn.classList.remove("hide");

\t\tvar el = document.getElementById("frames").children;
\t\tfor (var i = 0; i < el.length; i++) {{
\t\t\tvar e = el[i];
\t\t\tvar a = find_child(e, "rect").attributes;
\t\t\tvar ex = parseFloat(a.x.value);
\t\t\tvar ew = parseFloat(a.width.value);
\t\t\tvar upstack;
\t\t\t// Is it an ancestor
\t\t\tif ({inverted} == 0) {{
\t\t\t\tupstack = parseFloat(a.y.value) > ymin;
\t\t\t}} else {{
\t\t\t\tupstack = parseFloat(a.y.value) < ymin;
\t\t\t}}
\t\t\tif (upstack) {{
\t\t\t\t// Direct ancestor
\t\t\t\tif (ex <= xmin && (ex+ew+fudge) >= xmax) {{
\t\t\t\t\te.classList.add("parent");
\t\t\t\t\tzoom_parent(e);
\t\t\t\t\tupdate_text(e);
\t\t\t\t}}
\t\t\t\t// not in current path
\t\t\t\telse
\t\t\t\t\te.classList.add("hide");
\t\t\t}}
\t\t\t// Children maybe
\t\t\telse {{
\t\t\t\t// no common path
\t\t\t\tif (ex < xmin || ex + fudge >= xmax) {{
\t\t\t\t\te.classList.add("hide");
\t\t\t\t}}
\t\t\t\telse {{
\t\t\t\t\tzoom_child(e, xmin, ratio);
\t\t\t\t\tupdate_text(e);
\t\t\t\t}}
\t\t\t}}
\t\t}}
\t\tsearch();
\t}}
\tfunction unzoom(dont_update_text) {{
\t\tunzoombtn.classList.add("hide");
\t\tvar el = document.getElementById("frames").children;
\t\tfor(var i = 0; i < el.length; i++) {{
\t\t\tel[i].classList.remove("parent");
\t\t\tel[i].classList.remove("hide");
\t\t\tzoom_reset(el[i]);
\t\t\tif(!dont_update_text) update_text(el[i]);
\t\t}}
\t\tsearch();
\t}}
\tfunction clearzoom() {{
\t\tunzoom();

\t\t// remove zoom state
\t\tvar params = get_params();
\t\tif (params.x) delete params.x;
\t\tif (params.y) delete params.y;
\t\thistory.replaceState(null, null, parse_params(params));
\t}}

\t// search
\tfunction toggle_ignorecase() {{
\t\tignorecase = !ignorecase;
\t\tif (ignorecase) {{
\t\t\tignorecaseBtn.classList.add("show");
\t\t}} else {{
\t\t\tignorecaseBtn.classList.remove("show");
\t\t}}
\t\treset_search();
\t\tsearch();
\t}}
\tfunction reset_search() {{
\t\tvar el = document.querySelectorAll("#frames rect");
\t\tfor (var i = 0; i < el.length; i++) {{
\t\t\torig_load(el[i], "fill")
\t\t}}
\t\tvar params = get_params();
\t\tdelete params.s;
\t\thistory.replaceState(null, null, parse_params(params));
\t}}
\tfunction search_prompt() {{
\t\tif (!searching) {{
\t\t\tvar term = prompt("Enter a search term (regexp " +
\t\t\t    "allowed, eg: ^ext4_)"
\t\t\t    + (ignorecase ? ", ignoring case" : "")
\t\t\t    + "\\nPress Ctrl-i to toggle case sensitivity", "");
\t\t\tif (term != null) search(term);
\t\t}} else {{
\t\t\treset_search();
\t\t\tsearching = 0;
\t\t\tcurrentSearchTerm = null;
\t\t\tsearchbtn.classList.remove("show");
\t\t\tsearchbtn.firstChild.nodeValue = "Search"
\t\t\tmatchedtxt.classList.add("hide");
\t\t\tmatchedtxt.firstChild.nodeValue = ""
\t\t}}
\t}}
\tfunction search(term) {{
\t\tif (term) currentSearchTerm = term;
\t\tif (currentSearchTerm === null) return;

\t\tvar re = new RegExp(currentSearchTerm, ignorecase ? 'i' : '');
\t\tvar el = document.getElementById("frames").children;
\t\tvar matches = new Object();
\t\tvar maxwidth = 0;
\t\tfor (var i = 0; i < el.length; i++) {{
\t\t\tvar e = el[i];
\t\t\tvar func = g_to_func(e);
\t\t\tvar rect = find_child(e, "rect");
\t\t\tif (func == null || rect == null)
\t\t\t\tcontinue;

\t\t\t// Save max width. Only works as we have a root frame
\t\t\tvar w = parseFloat(rect.attributes.width.value);
\t\t\tif (w > maxwidth)
\t\t\t\tmaxwidth = w;

\t\t\tif (func.match(re)) {{
\t\t\t\t// highlight
\t\t\t\tvar x = parseFloat(rect.attributes.x.value);
\t\t\t\torig_save(rect, "fill");
\t\t\t\trect.attributes.fill.value = "{searchcolor}";

\t\t\t\t// remember matches
\t\t\t\tif (matches[x] == undefined) {{
\t\t\t\t\tmatches[x] = w;
\t\t\t\t}} else {{
\t\t\t\t\tif (w > matches[x]) {{
\t\t\t\t\t\t// overwrite with parent
\t\t\t\t\t\tmatches[x] = w;
\t\t\t\t\t}}
\t\t\t\t}}
\t\t\t\tsearching = 1;
\t\t\t}}
\t\t}}
\t\tif (!searching)
\t\t\treturn;
\t\tvar params = get_params();
\t\tparams.s = currentSearchTerm;
\t\thistory.replaceState(null, null, parse_params(params));

\t\tsearchbtn.classList.add("show");
\t\tsearchbtn.firstChild.nodeValue = "Reset Search";

\t\t// calculate percent matched, excluding vertical overlap
\t\tvar count = 0;
\t\tvar lastx = -1;
\t\tvar lastw = 0;
\t\tvar keys = Array();
\t\tfor (k in matches) {{
\t\t\tif (matches.hasOwnProperty(k))
\t\t\t\tkeys.push(k);
\t\t}}
\t\t// sort the matched frames by their x location
\t\t// ascending, then width descending
\t\tkeys.sort(function(a, b){{
\t\t\treturn a - b;
\t\t}});
\t\t// Step through frames saving only the biggest bottom-up frames
\t\t// thanks to the sort order. This relies on the tree property
\t\t// where children are always smaller than their parents.
\t\tvar fudge = 0.0001;\t// JavaScript floating point
\t\tfor (var k in keys) {{
\t\t\tvar x = parseFloat(keys[k]);
\t\t\tvar w = matches[keys[k]];
\t\t\tif (x >= lastx + lastw - fudge) {{
\t\t\t\tcount += w;
\t\t\t\tlastx = x;
\t\t\t\tlastw = w;
\t\t\t}}
\t\t}}
\t\t// display matched percent
\t\tmatchedtxt.classList.remove("hide");
\t\tvar pct = 100 * count / maxwidth;
\t\tif (pct != 100) pct = pct.toFixed(1)
\t\tmatchedtxt.firstChild.nodeValue = "Matched: " + pct + "%";
\t}}
]]>
</script>
"""


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def parse_args():
    parser = argparse.ArgumentParser(
        description="Flame graph stack visualization generator.",
        usage="%(prog)s [options] [infile] > outfile.svg",
    )
    parser.add_argument("infile", nargs="?", default=None,
                        help="Input file (default: stdin)")
    parser.add_argument("--title", default="",
                        help="Change title text")
    parser.add_argument("--subtitle", default="",
                        help="Second level title (optional)")
    parser.add_argument("--width", type=int, default=1200,
                        help="Width of image (default: 1200)")
    parser.add_argument("--height", type=int, default=16,
                        help="Height of each frame (default: 16)")
    parser.add_argument("--minwidth", default="0.1",
                        help='Omit smaller functions (pixels or "%%"; default: 0.1)')
    parser.add_argument("--fonttype", default="Verdana",
                        help="Font type (default: Verdana)")
    parser.add_argument("--fontsize", type=float, default=12,
                        help="Font size (default: 12)")
    parser.add_argument("--fontwidth", type=float, default=0.59,
                        help="Font width ratio (default: 0.59)")
    parser.add_argument("--countname", default="samples",
                        help='Count type label (default: "samples")')
    parser.add_argument("--nametype", default="Function:",
                        help='Name type label (default: "Function:")')
    parser.add_argument("--colors", default="hot",
                        help="Color palette (hot, mem, io, wakeup, chain, java, js, perl, "
                             "red, green, blue, aqua, yellow, purple, orange)")
    parser.add_argument("--bgcolors", default="",
                        help="Background colors (yellow, blue, green, grey, or #rrggbb)")
    parser.add_argument("--hash", action="store_true",
                        help="Colors are keyed by function name hash")
    parser.add_argument("--random", action="store_true",
                        help="Colors are randomly generated")
    parser.add_argument("--cp", action="store_true",
                        help="Use consistent palette (palette.map)")
    parser.add_argument("--reverse", action="store_true",
                        help="Generate stack-reversed flame graph")
    parser.add_argument("--inverted", action="store_true",
                        help="Icicle graph")
    parser.add_argument("--flamechart", action="store_true",
                        help="Produce a flame chart (sort by time, do not merge stacks)")
    parser.add_argument("--negate", action="store_true",
                        help="Switch differential hues (blue<->red)")
    parser.add_argument("--notes", default="",
                        help="Add notes comment in SVG (for debugging)")
    parser.add_argument("--nameattr", default=None,
                        help="File holding function attributes")
    parser.add_argument("--total", default=None, type=float,
                        help="Override total count")
    parser.add_argument("--factor", default=1.0, type=float,
                        help="Factor to scale counts by")
    parser.add_argument("--encoding", default=None,
                        help="Encoding for SVG XML header")
    return parser.parse_args()


def main():
    args = parse_args()

    # tunables
    fonttype = args.fonttype
    imagewidth = args.width
    frameheight = args.height
    fontsize = args.fontsize
    fontwidth = args.fontwidth
    countname = args.countname
    nametype = args.nametype
    colors_name = args.colors
    bgcolors = args.bgcolors
    use_hash = args.hash
    use_rand = args.random
    use_palette = args.cp
    stackreverse = args.reverse
    inverted = args.inverted
    flamechart = args.flamechart
    negate = args.negate
    notestext = args.notes
    subtitletext = args.subtitle
    titletext = args.title
    encoding = args.encoding
    nameattrfile = args.nameattr
    timemax = args.total
    factor = args.factor
    minwidth = args.minwidth

    pal_file = "palette.map"
    palette_map = {}
    searchcolor = "rgb(230,0,230)"

    titledefault = "Flame Graph"
    titleinverted = "Icicle Graph"

    # internals
    ypad1 = fontsize * 3        # pad top, include title
    ypad2 = fontsize * 2 + 10   # pad bottom, include labels
    ypad3 = fontsize * 2        # pad top, include subtitle (optional)
    xpad = 10                   # pad left and right
    framepad = 1                # vertical padding for frames
    depthmax = 0

    nameattr = {}

    if flamechart and titletext == "":
        titletext = "Flame Chart"

    if titletext == "":
        titletext = titleinverted if inverted else titledefault

    if nameattrfile:
        with open(nameattrfile) as fh:
            for line in fh:
                line = line.rstrip("\n")
                parts = line.split("\t", 1)
                if len(parts) < 2:
                    print(f"Invalid format in {nameattrfile}", file=sys.stderr)
                    sys.exit(1)
                funcname, attrstr = parts
                pairs = attrstr.split("\t")
                nameattr[funcname] = {}
                for pair in pairs:
                    kv = pair.split("=", 1)
                    if len(kv) == 2:
                        nameattr[funcname][kv[0]] = kv[1]

    if '<' in notestext or '>' in notestext:
        print("Notes string can't contain < or >", file=sys.stderr)
        sys.exit(1)

    # Validate minwidth
    m = re.match(r'^([0-9.]+)%?$', minwidth)
    if m:
        minwidth_f = float(m.group(1))
    else:
        print(f"Value '{minwidth}' is invalid for minwidth, expected a float.",
              file=sys.stderr)
        sys.exit(1)

    # background colors
    if bgcolors == "":
        if colors_name == "mem":
            bgcolors = "green"
        elif colors_name in ("io", "wakeup", "chain"):
            bgcolors = "blue"
        elif colors_name in ("red", "green", "blue", "aqua", "yellow", "purple", "orange"):
            bgcolors = "grey"
        else:
            bgcolors = "yellow"

    if bgcolors == "yellow":
        bgcolor1, bgcolor2 = "#eeeeee", "#eeeeb0"
    elif bgcolors == "blue":
        bgcolor1, bgcolor2 = "#eeeeee", "#e0e0ff"
    elif bgcolors == "green":
        bgcolor1, bgcolor2 = "#eef2ee", "#e0ffe0"
    elif bgcolors == "grey":
        bgcolor1, bgcolor2 = "#f8f8f8", "#e8e8e8"
    elif re.match(r'^#......$', bgcolors):
        bgcolor1 = bgcolor2 = bgcolors
    else:
        print(f'Unrecognized bgcolor option "{bgcolors}"', file=sys.stderr)
        sys.exit(1)

    # -----------------------------------------------------------------------
    # Read input
    # -----------------------------------------------------------------------
    if args.infile:
        with open(args.infile, encoding="utf-8") as fh:
            lines = fh.readlines()
    else:
        lines = sys.stdin.readlines()

    data = []
    for raw_line in lines:
        line = raw_line.rstrip("\n")
        if stackreverse:
            m_line = re.match(r'^(.*)\s+?(\d+(?:\.\d*)?)$', line)
            if not m_line:
                continue
            stack = m_line.group(1)
            samples = m_line.group(2)
            samples2 = None
            m2 = re.match(r'^(.*)\s+?(\d+(?:\.\d*)?)$', stack)
            if m2:
                samples2 = samples
                stack = m2.group(1)
                samples = m2.group(2)
                rev = ";".join(reversed(stack.split(";")))
                data.insert(0, f"{rev} {samples} {samples2}")
            else:
                rev = ";".join(reversed(stack.split(";")))
                data.insert(0, f"{rev} {samples}")
        else:
            data.insert(0, line)

    if flamechart:
        sorted_data = list(reversed(data))
    else:
        sorted_data = sorted(data)

    # -----------------------------------------------------------------------
    # Process and merge frames
    # -----------------------------------------------------------------------
    Node = {}
    Tmp = {}
    last = []
    time_val = 0
    delta = None
    ignored = 0
    maxdelta = 1

    for entry in sorted_data:
        entry = entry.rstrip("\n")
        m_entry = re.match(r'^(.*)\s+?(\d+(?:\.\d*)?)$', entry)
        if not m_entry:
            ignored += 1
            continue
        stack = m_entry.group(1)
        samples = float(m_entry.group(2))

        # differential extra column
        samples2 = None
        m2 = re.match(r'^(.*)\s+?(\d+(?:\.\d*)?)$', stack)
        if m2:
            samples2 = samples
            stack = m2.group(1)
            samples = float(m2.group(2))

        delta = None
        if samples2 is not None:
            delta = samples2 - samples
            if abs(delta) > maxdelta:
                maxdelta = abs(delta)

        # chain graph annotation
        if colors_name == "chain":
            parts = stack.split(";--;")
            stack = parts[0]
            stack += ";--;"
            newparts = []
            for part in parts[1:]:
                part = part.replace(";", "_[w];")
                part += "_[w]"
                newparts.append(part)
            stack += ";--;".join(parts[1:])

        last = flow(last, [''] + stack.split(";"), time_val, delta, Node, Tmp)

        if samples2 is not None:
            time_val += samples2
        else:
            time_val += samples

    flow(last, [], time_val, delta, Node, Tmp)

    if countname == "samples":
        if time_val < 100:
            print(f"Stack count is low ({time_val}). Did something go wrong?",
                  file=sys.stderr)

    if ignored:
        print(f"Ignored {ignored} lines with invalid format", file=sys.stderr)

    if not time_val:
        print("ERROR: No stack counts found", file=sys.stderr)
        im = SVG()
        imageheight = fontsize * 5
        im.header(imagewidth, imageheight, encoding, notestext)
        im.string_ttf(None, int(imagewidth / 2), fontsize * 2,
                       "ERROR: No valid input provided to flamegraph.py.")
        sys.stdout.write(im.svg())
        sys.exit(2)

    if timemax and timemax < time_val:
        if timemax / time_val > 0.02:
            print(f"Specified --total {timemax} is less than actual total "
                  f"{time_val}, so ignored", file=sys.stderr)
        timemax = None
    if not timemax:
        timemax = time_val

    widthpertime = (imagewidth - 2 * xpad) / timemax

    # minwidth as percentage or pixels
    if minwidth.endswith("%"):
        minwidth_time = timemax * minwidth_f / 100
    else:
        minwidth_time = minwidth_f / widthpertime

    # prune blocks that are too narrow and determine max depth
    to_delete = []
    for id_key, node in Node.items():
        parts = id_key.split(";")
        func = parts[0]
        depth = int(parts[1])
        etime = float(parts[2])
        stime = node["stime"]

        if (etime - stime) < minwidth_time:
            to_delete.append(id_key)
            continue
        if depth > depthmax:
            depthmax = depth

    for k in to_delete:
        del Node[k]

    # -----------------------------------------------------------------------
    # Draw canvas
    # -----------------------------------------------------------------------
    imageheight = ((depthmax + 1) * frameheight) + ypad1 + ypad2
    if subtitletext:
        imageheight += ypad3
    titlesize = fontsize + 5

    im = SVG()
    black = SVG.color_allocate(0, 0, 0)
    vdgrey = SVG.color_allocate(160, 160, 160)
    dgrey = SVG.color_allocate(200, 200, 200)

    im.header(imagewidth, imageheight, encoding, notestext)

    # defs + style + script
    inc = f"""\
<defs>
\t<linearGradient id="background" y1="0" y2="1" x1="0" x2="0" >
\t\t<stop stop-color="{bgcolor1}" offset="5%" />
\t\t<stop stop-color="{bgcolor2}" offset="95%" />
\t</linearGradient>
</defs>
<style type="text/css">
\ttext {{ font-family:{fonttype}; font-size:{fontsize}px; fill:{black}; }}
\t#search, #ignorecase {{ opacity:0.1; cursor:pointer; }}
\t#search:hover, #search.show, #ignorecase:hover, #ignorecase.show {{ opacity:1; }}
\t#subtitle {{ text-anchor:middle; font-color:{vdgrey}; }}
\t#title {{ text-anchor:middle; font-size:{titlesize}px}}
\t#unzoom {{ cursor:pointer; }}
\t#frames > *:hover {{ stroke:black; stroke-width:0.5; cursor:pointer; }}
\t.hide {{ display:none; }}
\t.parent {{ opacity:0.5; }}
</style>
"""
    inc += js_code(nametype, fontsize, fontwidth, xpad,
                   1 if inverted else 0, searchcolor)
    im.include(inc)

    im.filled_rectangle(0, 0, imagewidth, imageheight, 'url(#background)')
    im.string_ttf("title", int(imagewidth / 2), fontsize * 2, titletext)
    if subtitletext:
        im.string_ttf("subtitle", int(imagewidth / 2), fontsize * 4, subtitletext)
    im.string_ttf("details", xpad, imageheight - (ypad2 / 2), " ")
    im.string_ttf("unzoom", xpad, fontsize * 2, "Reset Zoom", 'class="hide"')
    im.string_ttf("search", imagewidth - xpad - 100, fontsize * 2, "Search")
    im.string_ttf("ignorecase", imagewidth - xpad - 16, fontsize * 2, "ic")
    im.string_ttf("matched", imagewidth - xpad - 100, imageheight - (ypad2 / 2), " ")

    if use_palette:
        read_palette(palette_map, pal_file)

    # -------------------------------------------------------------------
    # Draw frames
    # -------------------------------------------------------------------
    im.group_start({"id": "frames"})

    for id_key, node in Node.items():
        parts = id_key.split(";")
        func = parts[0]
        depth = int(parts[1])
        etime = float(parts[2])
        stime = node["stime"]
        node_delta = node.get("delta")

        if func == "" and depth == 0:
            etime = timemax

        x1 = xpad + stime * widthpertime
        x2 = xpad + etime * widthpertime

        if not inverted:
            y1 = imageheight - ypad2 - (depth + 1) * frameheight + framepad
            y2 = imageheight - ypad2 - depth * frameheight
        else:
            y1 = ypad1 + depth * frameheight
            y2 = ypad1 + (depth + 1) * frameheight - framepad

        samples_val = f"{(etime - stime) * factor:.0f}"
        samples_txt = add_commas(samples_val)

        if func == "" and depth == 0:
            info = f"all ({samples_txt} {countname}, 100%)"
        else:
            pct = f"{(100 * float(samples_val)) / (timemax * factor):.2f}"
            escaped_func = func
            escaped_func = escaped_func.replace("&", "&amp;")
            escaped_func = escaped_func.replace("<", "&lt;")
            escaped_func = escaped_func.replace(">", "&gt;")
            escaped_func = escaped_func.replace('"', "&quot;")
            escaped_func = re.sub(r'_\[[kwij]\]$', '', escaped_func)
            if node_delta is None:
                info = f"{escaped_func} ({samples_txt} {countname}, {pct}%)"
            else:
                d = -node_delta if negate else node_delta
                deltapct = f"{(100 * d) / (timemax * factor):.2f}"
                if d > 0:
                    deltapct = f"+{deltapct}"
                info = f"{escaped_func} ({samples_txt} {countname}, {pct}%; {deltapct}%)"

        na = dict(nameattr.get(func, {}))  # shallow clone
        na.setdefault("title", info)
        im.group_start(na)

        if func == "--":
            col = vdgrey
        elif func == "-":
            col = dgrey
        elif node_delta is not None:
            col = color_scale(node_delta, maxdelta, negate)
        elif use_palette:
            col = color_map(palette_map, colors_name, use_hash, func, use_rand)
        else:
            col = color(colors_name, use_hash, func, use_rand)

        im.filled_rectangle(x1, y1, x2, y2, col, 'rx="2" ry="2"')

        chars = int((x2 - x1) / (fontsize * fontwidth))
        text = ""
        if chars >= 3:
            raw_func = re.sub(r'_\[[kwij]\]$', '', func)
            text = raw_func[:chars]
            if chars < len(raw_func):
                text = text[:-2] + ".."
            text = text.replace("&", "&amp;")
            text = text.replace("<", "&lt;")
            text = text.replace(">", "&gt;")
        im.string_ttf(None, x1 + 3, 3 + (y1 + y2) / 2, text)

        im.group_end(na)

    im.group_end()

    sys.stdout.write(im.svg())

    if use_palette:
        write_palette(palette_map, pal_file)


if __name__ == "__main__":
    main()
