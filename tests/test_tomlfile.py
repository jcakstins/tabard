"""The reader of TOML a user wrote: tomllib's result, with one limit on nesting that no platform's stack decides."""

import tomllib

import pytest

from tabard import tomlfile
from tabard.errors import InvalidError, TabardError

TOO_DEEP = "not valid TOML: tables and keys nest at most 32 levels"


def dotted(levels: int) -> str:
    return "[" + ".".join(["a"] * levels) + "]\n"


def inline(levels: int) -> str:
    return "x = " + "{a = " * levels + "1" + "}" * levels + "\n"


def arrays(levels: int) -> str:
    return "x = " + "[" * levels + "1" + "]" * levels + "\n"


GOOD = {
    "an empty file": "",
    "scalars": 'name = "kit"\nsize = 12\nratio = 1.25\nflag = true\n',
    "tables and an array of tables": '[a.b]\nc = 1\n\n[[row]]\nx = "y"\n[[row]]\nx = "z"\n',
    "a dotted header at the limit": dotted(32),
    "inline tables at the limit": inline(32),
    "arrays at the limit": arrays(32),
}


@pytest.mark.parametrize("text", GOOD.values(), ids=GOOD.keys())
def test_a_file_within_the_limit_reads_as_tomllib_reads_it(text):
    assert tomlfile.loads(text) == tomllib.loads(text)


BAD = {
    "a dotted header one level past the limit": dotted(33),
    "inline tables one level past the limit": inline(33),
    "arrays one level past the limit": arrays(33),
    "a key of a thousand parts: a parser limit on some Pythons, none on others": dotted(1200),
    "inline tables too deep for any parser's stack": inline(5000),
    "arrays too deep for any parser's stack": arrays(5000),
    "a dotted key in a table": "[a]\n" + ".".join(["k"] * 40) + " = 1\n",
    "an array of tables one level past the limit": "[[" + ".".join(["a"] * 33) + "]]\n",
}


@pytest.mark.parametrize("text", BAD.values(), ids=BAD.keys())
def test_a_file_nested_past_the_limit_is_refused_the_same_way_everywhere(text):
    with pytest.raises(InvalidError, match=TOO_DEEP):
        tomlfile.loads(text)


def test_a_syntax_error_is_refused_naming_what_tomllib_found():
    with pytest.raises(InvalidError, match=r"not valid TOML: .*") as refusal:
        tomlfile.loads("[colors\n")
    assert isinstance(refusal.value, TabardError)
