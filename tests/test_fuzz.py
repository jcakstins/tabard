"""Fuzzing: dynamic analysis of every boundary where untrusted input enters, through the public API.

The inputs are Markdown text, a brand kit (its `tabard.toml`, SVG logos and icons), a bibliography (`.bib`), a citation
style (`.csl`), Mermaid source and SVG pictures. Each test generates inputs two ways: free text, and mutations of a
valid seed (text inserted, deleted, replaced, a slice repeated thousands of times, a token of the format's own
syntax dropped in), so most inputs are almost valid and reach deep into the parsers.

The property, for every input: the call returns, or raises a `TabardError` that is not an `InternalError`. A traceback
from a dependency, a panic that crossed into Python (`InternalError` is the core catching one), a hang and unbounded
memory are findings. Memory and hangs are the process's: `tools/run_capped.py` (the `poe test` task and the scheduled
job) kills a run at the cap or the deadline. A test's `deadline` stops a hang that ends; it is large (an input is
refused or drawn in a second or two), so it never measures speed.

The property needs no oracle but the exception types. An input that found a defect is kept as an `@example` row of its
test, so it replays on every run. The scheduled job (`.github/workflows/fuzz.yml`) widens the search:
`TABARD_FUZZ_SCALE=N` multiplies every test's examples by N and draws a new seed on each run. The Rust core's parsers
have their own coverage-guided targets (`crates/core/fuzz`).
"""

import json
import math
import os
import re
import shutil
import tempfile
import tomllib
from collections.abc import Callable, Sequence
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

import tabard as tb
from tabard import Brand, Diagram, Report, TabardError
from tabard.blocks import markdown, markdown_parts
from tabard.errors import InternalError
from tabard.refs import Bibliography

pytestmark = [
    pytest.mark.fuzz,
    # a failing input of 20 kB or more is reported whole: the warning must not replace the failure (warnings are errors)
    pytest.mark.filterwarnings("ignore:Generating overly large repr:hypothesis.errors.HypothesisWarning"),
]

SCALE = int(os.environ.get("TABARD_FUZZ_SCALE", "1"))
"""How many times a run's examples are those of the normal test run; above 1 the seed is new on every run."""
HANG = timedelta(seconds=60)
"""The time one example may take before it is a finding: an input is refused or drawn in a second or two."""
THEME = Path(tb.__file__).parent / "kits" / "tabard"
SEEDS = Path(__file__).parents[1] / "crates" / "core" / "fuzz" / "seeds"
"""The valid inputs the coverage-guided fuzz targets of the Rust core start from; these tests mutate them too."""
FONTS = Path(__file__).parent / "fonts"
SANS, MONO = FONTS / "lexend" / "Lexend-wght.ttf", FONTS / "courier-prime" / "CourierPrime-Regular.ttf"


def seeds(folder: str) -> list[str]:
    """The texts of the seed files in `SEEDS/folder`, by file name."""
    return [file.read_text(encoding="utf-8") for file in sorted((SEEDS / folder).iterdir())]


def fuzz(examples: int) -> settings:
    """The settings of a fuzz test: `examples` in the normal run, `SCALE` times as many in the scheduled one."""
    return settings(
        max_examples=examples * SCALE,
        derandomize=SCALE == 1,
        deadline=HANG,
        suppress_health_check=list(HealthCheck),
        report_multiple_bugs=True,
    )


REPEATS = [2, 3, 8, 64, 500, 2000]
"""How many times a slice may be repeated: mostly a few, sometimes enough to make a deep nesting or a tag of thousands
of attributes."""
VALUES = [
    "0",
    "-1",
    "1",
    "0.0001",
    "1e308",
    "-1e308",
    "1e-308",
    "nan",
    "inf",
    "99999999999999999999",
    "none",
    "",
    " ",
    "#fff",
    "#GGGGGG",
    "url(#a)",
    "a" * 300,
    "../../x",
    "/etc/passwd",
    "\u0000",
    "\u202e",
    "\u00e9",
]
"""Values a number, a colour, a path or a name may be set to, valid in some places and not in others."""


@st.composite
def mutated(draw: st.DrawFn, seeds: Sequence[str], tokens: Sequence[str]) -> str:
    """Text a few edits away from one of `seeds`: a token or a few characters inserted, a slice deleted, replaced, moved
    or repeated (a deep nesting, a tag of thousands of attributes)."""
    text = draw(st.sampled_from(seeds))
    for _ in range(draw(st.integers(1, 3))):
        at = draw(st.integers(0, len(text)))
        end = draw(st.integers(at, min(len(text), at + 60)))
        how = draw(st.sampled_from(["insert", "delete", "replace", "repeat", "move"]))
        piece = draw(st.sampled_from(tokens) | st.text(max_size=8))
        if how == "insert":
            text = text[:at] + piece + text[at:]
        elif how == "delete":
            text = text[:at] + text[end:]
        elif how == "replace":
            text = text[:at] + piece + text[end:]
        elif how == "repeat":
            slice_ = text[at:end] or piece or " "
            text = text[:at] + slice_ * min(draw(st.sampled_from(REPEATS)), LARGEST // len(slice_)) + text[end:]
        else:
            text = text[:at] + text[end:] + text[at:end]
    return text


LARGEST = 20_000
"""The most characters a repeated slice adds: enough for thousands of attributes or a deep nesting, and a report of the
input (Hypothesis prints it, and warns above 32 kB) that stays readable."""
ATTRIBUTE = re.compile(r'="[^"]*"')
START_TAG = re.compile(r"<[A-Za-z][^<>]*?(?=/?>)")


@st.composite
def edited_xml(draw: st.DrawFn, seeds: Sequence[str], names: Sequence[str]) -> str:
    """XML a few edits away from one of `seeds` that stays well-formed, so it reaches past the XML reader: an attribute
    set to one of `VALUES`, the text between two tags replaced, an attribute of one of `names` added to a tag (or
    thousands), a tag and its content repeated or moved."""
    text = draw(st.sampled_from(seeds))
    for _ in range(draw(st.integers(1, 4))):
        how = draw(st.sampled_from(["value", "value", "text", "attribute", "attributes", "repeat", "nest"]))
        if how == "value" and (found := list(ATTRIBUTE.finditer(text))):
            hit = found[draw(st.integers(0, len(found) - 1))]
            value = draw(st.sampled_from(VALUES)).replace("&", "&amp;").replace('"', "&quot;").replace("<", "&lt;")
            text = text[: hit.start()] + f'="{value}"' + text[hit.end() :]
        elif how in {"attribute", "attributes"} and (found := list(START_TAG.finditer(text))):
            hit = found[draw(st.integers(0, len(found) - 1))]
            name = draw(st.sampled_from(names))
            value = draw(st.sampled_from(VALUES)).replace("&", "&amp;").replace('"', "&quot;").replace("<", "&lt;")
            many = min(draw(st.sampled_from(REPEATS)), LARGEST // (len(name) + 8)) if how == "attributes" else 1
            value = value if many == 1 else "1"
            added = "".join(f' {name}{i if many > 1 else ""}="{value}"' for i in range(many))
            text = text[: hit.end()] + added + text[hit.end() :]
        elif how == "text":
            at = draw(st.integers(0, len(text)))
            end = text.find("<", at)
            if end >= 0 and text.rfind(">", 0, at) >= 0:
                value = draw(st.sampled_from(VALUES) | st.text(max_size=20)).replace("&", "&amp;").replace("<", "&lt;")
                text = text[: text.rfind(">", 0, at) + 1] + value + text[end:]
        elif how in {"repeat", "nest"} and (found := list(START_TAG.finditer(text))):
            hit = found[draw(st.integers(0, len(found) - 1))]
            close = text.find(">", hit.end())
            if text[close - 1] == "/":  # a tag with no content: repeat it
                tag = text[hit.start() : close + 1]
                text = (
                    text[: hit.start()]
                    + tag * min(draw(st.sampled_from(REPEATS)), LARGEST // len(tag))
                    + text[close + 1 :]
                )
            elif how == "nest":  # a tag with content: open it thousands of times and close each
                name = hit.group()[1:].split()[0]
                depth = min(draw(st.sampled_from(REPEATS)), LARGEST // (2 * len(name) + 5))
                text = text[: close + 1] + f"<{name}>" * depth + f"</{name}>" * depth + text[close + 1 :]
    return text


def keys_of(table: dict[str, Any]) -> list[tuple[dict[str, Any], str]]:
    """Every key of `table` and of the tables inside it (a table in a list too), each with the table that holds it."""
    found = []
    for key, item in table.items():
        found.append((table, key))
        for inner in item if isinstance(item, list) else [item]:
            if isinstance(inner, dict):
                found.extend(keys_of(inner))
    return found


@st.composite
def edited_toml(draw: st.DrawFn, seeds: Sequence[str]) -> str:
    """A TOML kit a few edits away from one of `seeds` that stays valid TOML: a value anywhere in it set to one of
    `VALUES` (as a string, a number, a list or a table of them), a key or a table dropped."""
    data = tomllib.loads(draw(st.sampled_from(seeds)))
    for _ in range(draw(st.integers(1, 4))):
        places = keys_of(data)
        table, key = places[draw(st.integers(0, len(places) - 1))]
        value = draw(st.sampled_from(VALUES))
        how = draw(st.sampled_from(["string", "number", "list", "table", "drop", "boolean"]))
        if how == "drop":
            del table[key]
        elif how == "string":
            table[key] = value
        elif how == "number":
            table[key] = draw(st.sampled_from([0, -1, 1, 7, 0.5, 1e308, -1e308, 1e-308, math.nan, math.inf, 2**63]))
        elif how == "boolean":
            table[key] = draw(st.booleans())
        elif how == "list":
            table[key] = [value] * draw(st.sampled_from([0, 1, 3, 64]))
        else:
            table[key] = {value or "x": value}
    return toml(data)


def toml(data: dict[str, Any], path: str = "") -> str:
    """`data` written as TOML: its values first, then each table and each array of tables under its own header."""
    lines = []
    tables = []
    for key, item in data.items():
        if isinstance(item, dict):
            tables.append((key, item))
        elif isinstance(item, list) and item and all(isinstance(each, dict) for each in item):
            tables.extend((key, each) for each in item)
        else:
            lines.append(f"{json.dumps(key)} = {value(item)}")
    for key, item in tables:
        name = f"{path}.{json.dumps(key)}" if path else json.dumps(key)
        array = isinstance(data[key], list)
        lines.append(f"\n[[{name}]]" if array else f"\n[{name}]")
        lines.append(toml(item, name))
    return "\n".join(lines)


def value(item: object) -> str:
    """The TOML of a value that is no table."""
    if isinstance(item, bool):
        return "true" if item else "false"
    if isinstance(item, float):
        return "nan" if math.isnan(item) else "inf" if math.isinf(item) and item > 0 else repr(item)
    if isinstance(item, list):
        return "[" + ", ".join(value(each) for each in item) + "]"
    if isinstance(item, dict):
        return "{" + ", ".join(f"{json.dumps(key)} = {value(each)}" for key, each in item.items()) + "}"
    return json.dumps(item)


def inputs(seeds: Sequence[str], tokens: Sequence[str]) -> st.SearchStrategy[str]:
    """Mostly mutated seeds, sometimes free text."""
    return st.one_of(mutated(seeds, tokens), mutated(seeds, tokens), st.text(max_size=400))


def xml_inputs(seeds: Sequence[str], tokens: Sequence[str], names: Sequence[str]) -> st.SearchStrategy[str]:
    """Mostly well-formed edits of `seeds`, some text-level mutations, sometimes free text."""
    return st.one_of(edited_xml(seeds, names), edited_xml(seeds, names), mutated(seeds, tokens), st.text(max_size=400))


def toml_inputs(seeds: Sequence[str], tokens: Sequence[str]) -> st.SearchStrategy[str]:
    """Mostly valid TOML edits of `seeds`, some text-level mutations, sometimes free text."""
    return st.one_of(edited_toml(seeds), edited_toml(seeds), mutated(seeds, tokens), st.text(max_size=400))


def refused_or_done(work: Callable[[], object]) -> None:
    """Run `work`: it returns, or raises a `TabardError`. An `InternalError` (a dependency panicked) and every other
    exception fail the test, the input in Hypothesis's report."""
    try:
        work()
    except InternalError:
        raise
    except TabardError:
        return


# --- Markdown ---------------------------------------------------------------------------------------------------------

MARKDOWN = seeds("markdown")
MARKDOWN_TOKENS = [
    "#",
    "##",
    "* ",
    "- ",
    "1. ",
    "> ",
    "```",
    "~~~",
    "`",
    "$",
    "$$",
    "[",
    "](",
    "]",
    "![",
    "[^1]",
    "[^1]: ",
    "[@",
    "{#",
    "}",
    "|",
    "|---|",
    "<",
    "<script>",
    "&#0;",
    "\\",
    "\n\n",
    "\r\n",
    "\u0000",
    "\u202e",
    "javascript:",
    "```mermaid\n",
]


@fuzz(400)
@pytest.mark.parametrize("parse", [markdown, markdown_parts], ids=["markdown", "markdown_parts"])
@given(text=inputs(MARKDOWN, MARKDOWN_TOKENS))
def test_any_markdown_parses_or_is_refused(parse, text):
    refused_or_done(lambda: parse(text))


@fuzz(40)
@given(text=inputs(MARKDOWN, MARKDOWN_TOKENS))
def test_any_markdown_in_a_report_saves_or_is_refused(text):
    def save() -> None:
        report = Report("Fuzz")
        report.add(text)
        with tempfile.TemporaryDirectory() as folder:
            report.save(Path(folder) / "out.pdf", Path(folder) / "out.html")

    refused_or_done(save)


# --- a bibliography and a citation style ------------------------------------------------------------------------------

BIB = seeds("bibliography")
BIB_TOKENS = ["@", "@article{", "{", "}", '"', "#", "=", ",", "and", "\\", "$", "%", "crossref", "xdata", "date", "\n"]
CSL = seeds("csl")
CSL_ATTRIBUTES = [
    "prefix",
    "suffix",
    "delimiter",
    "variable",
    "macro",
    "form",
    "match",
    "initialize-with",
    "and",
    "collapse",
    "et-al-min",
    "name",
    "x",
]
CSL_TOKENS = [
    "<",
    "</",
    "/>",
    "<!--",
    "<![CDATA[",
    '<!DOCTYPE x [<!ENTITY a "b">]>',
    "&a;",
    "&#x0;",
    ' a="1"',
    ' xmlns:x="u"',
    "<choose><if>",
    '<macro name="who"/>',
    '<text macro="who"/>',
    "<group>",
    "<layout>",
    '<sort><key variable="title"/></sort>',
    '<names variable="author">',
]


def cite_in_a_report(folder: Path, bib: str, style: str | None) -> None:
    """A report that cites the bibliography and lists it, in a bundled style or in the CSL text `style`."""
    (folder / "refs.bib").write_text(bib, encoding="utf-8")
    where: Path | str = "ieee"
    if style is not None:
        where = folder / "style.csl"
        where.write_text(style, encoding="utf-8")
    report = Report("Fuzz", bibliography=folder / "refs.bib", citation_style=where)
    report.add(
        "A claim " + "; ".join(f"[@{key}]" for key in Bibliography.load(folder / "refs.bib").keys) + ".",
        tb.references(),
    )
    report.save(folder / "out.pdf")


@fuzz(300)
@given(bib=inputs(BIB, BIB_TOKENS))
def test_any_bibliography_loads_or_is_refused(bib):
    def load() -> None:
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "refs.bib").write_text(bib, encoding="utf-8")
            Bibliography.load(Path(folder) / "refs.bib")

    refused_or_done(load)


@fuzz(300)
@given(style=xml_inputs(CSL, CSL_TOKENS, CSL_ATTRIBUTES))
def test_any_citation_style_loads_or_is_refused(style):
    def load() -> None:
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "refs.bib").write_text(BIB[0], encoding="utf-8")
            (Path(folder) / "style.csl").write_text(style, encoding="utf-8")
            Bibliography.load(Path(folder) / "refs.bib", str(Path(folder) / "style.csl"))

    refused_or_done(load)


@fuzz(40)
@given(bib=inputs(BIB[:1], BIB_TOKENS), style=st.none() | xml_inputs(CSL[:1], CSL_TOKENS, CSL_ATTRIBUTES))
def test_any_bibliography_and_style_in_a_report_save_or_are_refused(bib, style):
    def cite() -> None:
        with tempfile.TemporaryDirectory() as folder:
            cite_in_a_report(Path(folder), bib, style)

    refused_or_done(cite)


# --- SVG pictures -----------------------------------------------------------------------------------------------------

SVG = seeds("svg")
SVG_ATTRIBUTES = [
    "width",
    "height",
    "viewBox",
    "transform",
    "style",
    "fill",
    "stroke",
    "stroke-width",
    "stroke-dasharray",
    "font-size",
    "font-family",
    "href",
    "d",
    "points",
    "r",
    "x",
    "y",
    "opacity",
    "filter",
    "mask",
    "clip-path",
    "stdDeviation",
    "offset",
    "patternTransform",
    "textLength",
]
SVG_TOKENS = [
    "<",
    "</",
    "/>",
    "<!--",
    "<![CDATA[",
    '<!DOCTYPE svg [<!ENTITY a "b">]>',
    "&a;",
    "<script>",
    "<foreignObject>",
    '<use href="#x"/>',
    'href="file:///etc/passwd"',
    'href="http://example.org/x.png"',
    'style="fill:url(#x);font-size:1e308px"',
    'transform="scale(1e30) rotate(1e9)"',
    'viewBox="0 0 0 0"',
    'width="-1"',
    'stroke-dasharray="0.0001"',
    'stdDeviation="1e9"',
    "<tspan>",
    "<text>",
    "<symbol>",
    "<svg>",
    "<g>",
    "<filter>",
]


def draw_picture(svg: str) -> None:
    """Put the SVG in a report as a picture, and save the PDF and the web page."""
    with tempfile.TemporaryDirectory() as folder:
        (Path(folder) / "picture.svg").write_text(svg, encoding="utf-8")
        report = Report("Fuzz")
        report.add(tb.image(Path(folder) / "picture.svg", alt="A picture"))
        report.save(Path(folder) / "out.pdf", Path(folder) / "out.html")


@fuzz(100)
@given(svg=xml_inputs(SVG, SVG_TOKENS, SVG_ATTRIBUTES))
def test_any_svg_picture_saves_or_is_refused(svg):
    refused_or_done(lambda: draw_picture(svg))


# --- Mermaid ----------------------------------------------------------------------------------------------------------

MERMAID = [
    "flowchart LR\n  web[Web app] -->|HTTPS| api[Orders API]\n  api --> db[(Orders DB)]\n  subgraph s\n    db\n  end",
    "sequenceDiagram\n  participant S as Shopper\n  participant A as Orders API\n  S->>A: POST /orders\n  A-->>S: 201",
    "stateDiagram-v2\n  [*] --> Open\n  Open --> Paid: pay\n  Paid --> [*]",
    "classDiagram\n  class Order {\n    +total: int\n  }\n  Order --> Line : holds",
    "erDiagram\n  ORDER ||--o{ LINE : holds",
    "gantt\n  dateFormat YYYY-MM-DD\n  section Build\n  Design :d1, 2026-01-05, 5d\n  Code :d2, after d1, 9d",
    "mindmap\n  root((Orders))\n    Web\n    Shop",
    'pie title Pets\n  "Dogs" : 386\n  "Cats" : 85',
    "architecture-beta\n  service api(lucide:server)[Orders API]\n  service db(lucide:database)[Orders DB]\n"
    "  api:R --> L:db",
]
MERMAID_TOKENS = [
    "-->",
    "->>",
    "---",
    "subgraph x\n",
    "end\n",
    'click a href "javascript:alert(1)"\n',
    "classDef a fill:#f00\n",
    '%%{init: {"theme": "dark", "securityLevel": "loose"}}%%\n',
    "<script>",
    "<img src=x onerror=1>",
    '@{ icon: "lucide:database" }',
    "[",
    "]",
    "(",
    ")",
    "{",
    "}",
    '"',
    "\n  ",
    "linkStyle 0 stroke:#f00\n",
]


@fuzz(60)
@given(source=inputs(MERMAID, MERMAID_TOKENS))
def test_any_mermaid_source_draws_or_is_refused(source):
    def draw() -> None:
        with tempfile.TemporaryDirectory() as folder:
            Diagram.from_mermaid(source).save(Path(folder) / "out.svg")

    refused_or_done(draw)


# --- a brand kit ------------------------------------------------------------------------------------------------------

LOGO = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"><rect width="10" height="10"/></svg>'
KIT = """\
name = "Fernhill"

[colors.light]
primary = "#7B2D8E"
background = "#FFFFFF"
series = ["#2976D4", "#189E6E"]

[colors.dark]
background = "#101418"
text = "#F2F2F2"
primary = "#C9A6D6"

[fonts]
heading = "fonts/Sans.ttf"
body = "fonts/Sans.ttf"
mono = "fonts/Mono.ttf"

[logos]
mark = { on-light = "logos/mark.svg", on-dark = "logos/mark.svg" }

[icons]
hub = "logos/mark.svg"

[page]
title = "band"

[[art.page]]
asset = { on-light = "logos/mark.svg", on-dark = "logos/mark.svg" }
box = [0.8, 0.0, 0.2, 0.2]
opacity = 0.2

[text]
heading-weight = 600

[citations]
form = "style"
"""
THEME_KIT = (THEME / "tabard.toml").read_text(encoding="utf-8")
KIT_TOKENS = [
    "[",
    "]",
    "[[",
    "]]",
    "=",
    '"',
    "'",
    "'''",
    '"""',
    "\n",
    "#",
    ".",
    "-1",
    "0",
    "1e308",
    "-1e308",
    "nan",
    "inf",
    "9999999999999999999",
    '"#GGGGGG"',
    '"../../etc/passwd"',
    '"/etc/passwd"',
    '"logos/mark.svg"',
    "[colors.light]\n",
    "[type]\n",
    "[page]\n",
    "[text]\n",
    "[diagram]\n",
    "[chart]\n",
    "[[art.page]]\n",
    "[space.page]\n",
    "box = [0, 0, 1e9, 1e9]\n",
    "size = 1e-9\n",
    "opacity = 7\n",
]


def use_kit(toml: str, logo: str, *, theme: bool, draw: bool) -> None:
    """Load a kit made of `toml` and `logo` (with the theme's own fonts and layouts when `theme`, else two fonts of
    the tests) and, if `draw`, set a report in it."""
    with tempfile.TemporaryDirectory() as scratch:
        folder = Path(scratch) / "kit"
        (folder / "logos").mkdir(parents=True)
        (folder / "logos" / "mark.svg").write_text(logo, encoding="utf-8")
        if theme:
            shutil.copytree(THEME / "fonts", folder / "fonts")
            shutil.copytree(THEME / "layouts", folder / "layouts")
        else:
            (folder / "fonts").mkdir()
            shutil.copyfile(SANS, folder / "fonts" / "Sans.ttf")
            shutil.copyfile(MONO, folder / "fonts" / "Mono.ttf")
        (folder / "tabard.toml").write_text(toml, encoding="utf-8")
        brand = Brand.load(folder)
        if draw:
            report = Report("Fuzz", brand=brand, plain=False)
            report.add("# Heading\n\nText with *emphasis*, `code` and $x^2$.\n\n- one\n- two\n", tb.note("A note."))
            report.save(Path(scratch) / "out.pdf", Path(scratch) / "out.html")


@fuzz(300)
@given(toml=toml_inputs([KIT], KIT_TOKENS), logo=xml_inputs([LOGO], SVG_TOKENS, SVG_ATTRIBUTES))
def test_any_brand_kit_loads_or_is_refused(toml, logo):
    refused_or_done(lambda: use_kit(toml, logo, theme=False, draw=False))


@fuzz(100)
@given(toml=toml_inputs([THEME_KIT], KIT_TOKENS))
def test_any_edit_of_the_built_in_theme_loads_or_is_refused(toml):
    refused_or_done(lambda: use_kit(toml, LOGO, theme=True, draw=False))


@fuzz(60)
@given(toml=toml_inputs([KIT], KIT_TOKENS), logo=xml_inputs([LOGO], SVG_TOKENS, SVG_ATTRIBUTES))
def test_any_brand_kit_that_loads_draws_a_report_or_is_refused(toml, logo):
    refused_or_done(lambda: use_kit(toml, logo, theme=False, draw=True))
