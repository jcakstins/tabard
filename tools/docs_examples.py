"""A griffe extension for the documentation site's API reference (`mkdocs.yml`): a docstring's doctest examples
(`>>> ` lines and their output, `tests/test_examples.py` runs them) are shown as Python code, not read as Markdown,
where `>>>` would be a quote three deep.
"""

import re

from griffe import Extension, Object

DOCTEST = re.compile(r"^>>> .*(?:\n(?![ \t]*$).*)*", flags=re.MULTILINE)
"""A doctest block: a `>>> ` line and every line up to the next blank one."""


class DoctestExamples(Extension):
    """Fence each doctest block of a docstring as `pycon`, so it is highlighted as a Python session."""

    def on_object(self, *, obj: Object, **_: object) -> None:
        """Fence the doctest blocks of `obj`'s docstring."""
        if obj.docstring is not None:
            obj.docstring.value = DOCTEST.sub(lambda block: f"```pycon\n{block.group(0)}\n```", obj.docstring.value)
