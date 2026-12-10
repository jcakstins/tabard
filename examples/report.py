"""A quarterly reliability review for a made-up service, as a report: a one-page summary first (what it covers, the
executive summary, the key results), then the report proper from page 2. Plain by default, for print: white paper, the
title in a light band. PDF in light and dark, PNG pages to look at, one web page and a Word file.

Run it with a folder to write into (default `out`): `python examples/report.py out`.
"""

import sys
from pathlib import Path

import tabard as tb

out = Path(sys.argv[1] if len(sys.argv) > 1 else "out")

months = [
    {"Month": "July", "Availability": "99.97 %", "Budget used": "30 %", "Incidents": 1},
    {"Month": "August", "Availability": "99.91 %", "Budget used": "90 %", "Incidents": 2},
    {"Month": "September", "Availability": "99.99 %", "Budget used": "10 %", "Incidents": 1},
]
incidents = [
    ["12 Jul", "18 min", "Uploads slow in eu-west", "A cold cache after a deploy"],
    ["4 Aug", "51 min", "Sync paused for 3 % of users", "Retry storm against the metadata store"],
    ["19 Aug", "22 min", "Sharing links failed", "An expired certificate on the link service"],
    ["27 Sep", "9 min", "Desktop clients logged out", "A token-signing key rotated early"],
]

r = tb.Report(
    "Wrenfield Sync: Q3 2026 reliability review",
    subtitle="Availability, incidents and what changes next quarter",
    author="Site Reliability Engineering",
    date="October 2026",
)  # plain=False: the theme's full look instead, with its cover page
r.summary(  # page 1, under the title, whenever it is called; it keeps to one page
    "This review covers how reliably Sync served its users from July to September 2026: its availability, the "
    "incidents that reached users, and what changes in the fourth quarter.",
    "## Executive summary",
    "- Sync kept its availability objective of 99.9 % in **every** month of the quarter.\n"
    "- August spent **90 %** of its error budget in one incident: clients retried failed uploads without limit.\n"
    "- Four incidents reached users, two fewer than in Q2, and service came back 13 minutes sooner on average.\n"
    "- The fix for August's incident, a retry budget in every client, leads the plan for Q4.",
    "## Key results",
    tb.metrics(
        tb.metric("99.96 %", "availability", change="+0.03 pt"),
        tb.metric("99.9 %", "objective"),
        tb.metric("4", "incidents", change="-2"),
        tb.metric("25 min", "mean time to restore", change="-13 min"),
    ),
    tb.note(
        "Approve a retry budget for every client before the December release.", kind="info", title="Decision needed"
    ),
)
r.add(  # the report proper, from page 2: without a cover the summary runs on into it unless a page break ends it
    tb.page_break(),
    "## Introduction",
    "Sync keeps files the same on every device a user signs in to. Its objective is that 99.9 % of each month's "
    "minutes are available; this review measures the quarter against it, looks at each incident that reached users, "
    "and sets out what changes next.",
    "## Availability by month",
    "Availability counts the minutes in which at least 99 % of sync requests succeeded; the error budget is the "
    "0.1 % of a month the objective allows to fail. See [the method](#method) for how both are measured.",
    tb.table(months, caption="Availability and error budget, July to September"),
    "## Incidents",
    "Four incidents reached users this quarter, two fewer than in Q2. Each has a written review; the causes are "
    "summarised here.",
    tb.table(incidents, columns=["Date", "Duration", "Impact", "Cause"], caption="Incidents that reached users"),
    tb.note(
        "Clients retried failed uploads at once and without limit, so a slow metadata store became a stopped one. "
        "Retries now back off and stop after five tries.",
        kind="warning",
        title="August: retries made a small fault large",
    ),
    "## What changes in Q4",
    tb.columns(
        tb.card("Limit retries everywhere", "Every client and service retries with backoff and a budget."),
        tb.card("Rotate keys by schedule", "Signing keys and certificates rotate from one calendar, with alerts."),
        tb.card("Warm caches on deploy", "A deploy waits until the new cache answers 95 % of reads."),
    ),
    "We also keep these from Q3:",
    "- weekly reviews of the error budget with each team;\n"
    "- a game day per quarter that replays the worst incident;\n"
    "- on-call hand-overs written in the incident channel.",
    "## Method {#method}",
    "Each minute counts as available when at least 99 % of sync requests in it succeed. The counts come from the "
    "load balancers' logs, with this query:",
    "```sql\nSELECT minute, 1.0 * ok / total AS share\nFROM sync_requests_per_minute\nWHERE month = '2026-08'\n```",
    "Questions go to the reliability team at <sre@wrenfield.example>.",
)

problems = r.save(out / "reliability-review.pdf")
problems += r.save(out / "reliability-review-dark.pdf", mode="dark")
problems += r.save(out / "reliability-review.png")  # one file per page: reliability-review-1.png, -2.png, ...
problems += r.save(out / "reliability-review.html")  # a web page in light and dark, following the reader's setting
problems += r.save(out / "reliability-review.docx")  # Word: editable text, tables and styles
assert problems == [], problems
