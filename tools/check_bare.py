"""The bare install (`pip install tabard`, no extra) draws a report, and a chart and a Mermaid diagram each name the
extra they need; with the `mermaid` extra, the same wheel draws a Mermaid diagram (it ships Mermaid's bundles).

Run with the interpreter of an environment holding only the built wheel (CI's `bare` job in project.yml):
`bare/bin/python tools/check_bare.py OUT_FOLDER`; with the wheel and its `mermaid` extra:
`mermaid/bin/python tools/check_bare.py OUT_FOLDER --mermaid`. The suite runs with every extra installed from the
checkout, so only this proves the core needs none and the wheel alone carries Mermaid.
"""

import sys
from pathlib import Path

import tabard as tb

CHART = {"data": {"values": [{"a": 1}]}, "mark": "bar", "encoding": {"y": {"field": "a"}}}
"""The smallest Vega-Lite chart."""
FLOWCHART = "flowchart LR\n  a --> b"
"""The smallest Mermaid diagram."""


def bare(out: Path) -> int:
    """Save a report as PDF into `out`, then a chart, and read a Mermaid diagram: each of those two must raise
    `ExtraError`, naming its extra.

    Returns:
        The exit code: 0 when all three hold, else 1.
    """
    report = tb.Report("Bare")
    report.add("A line.")
    problems = report.save(out / "bare.pdf")
    chart = tb.Report("Chart")
    chart.add(tb.figure(CHART))
    try:
        chart.save(out / "chart.pdf")
    except tb.ExtraError as error:
        said = str(error)
    else:
        said = "nothing: it saved"
    try:
        tb.Diagram.from_mermaid(FLOWCHART)
    except tb.ExtraError as error:
        mermaid = str(error)
    else:
        mermaid = "nothing: it was read"
    if problems or 'pip install "tabard[charts]"' not in said or 'pip install "tabard[mermaid]"' not in mermaid:
        print(f"check_bare: the report's problems {problems}; a chart: {said}; Mermaid: {mermaid}", file=sys.stderr)
        return 1
    print(f"check_bare: {out / 'bare.pdf'} saved with no extra; a chart says: {said}; Mermaid: {mermaid}")
    return 0


def with_mermaid(out: Path) -> int:
    """Save a report holding a Mermaid diagram as PDF into `out`.

    Returns:
        The exit code: 0 when it saves with no problem, else 1.
    """
    report = tb.Report("Mermaid")
    report.add(tb.Diagram.from_mermaid(FLOWCHART))
    problems = report.save(out / "mermaid.pdf")
    if problems:
        print(f"check_bare: a Mermaid diagram's problems {problems}", file=sys.stderr)
        return 1
    print(f"check_bare: {out / 'mermaid.pdf'} saved with a Mermaid diagram, from the wheel and its extra alone")
    return 0


def main(argv: list[str]) -> int:
    """Check the install `argv` names: `OUT_FOLDER` (bare) or `OUT_FOLDER --mermaid`.

    Returns:
        The exit code.
    """
    out = Path(argv[0])
    out.mkdir(parents=True, exist_ok=True)
    return with_mermaid(out) if argv[1:] == ["--mermaid"] else bare(out)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
