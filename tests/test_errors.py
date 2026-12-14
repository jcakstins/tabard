"""The exceptions: one base to catch, each also the builtin it replaces; one "did you mean" message for every choice."""

import pytest

import tabard
from tabard import BrandError, ExtraError, FontError, InvalidError, MarkdownError, TabardError, TypesetError
from tabard.errors import missing, unknown

ERRORS = [InvalidError, BrandError, TypesetError, FontError, MarkdownError]


def test_the_base_error_is_an_exception_a_caller_can_catch():
    with pytest.raises(TabardError, match="no luck"):
        raise TabardError("no luck")


def test_the_errors_are_exported_from_the_package():
    assert [getattr(tabard, error.__name__) for error in [TabardError, ExtraError, *ERRORS]] == [
        TabardError,
        ExtraError,
        *ERRORS,
    ]


def test_a_missing_extra_is_a_library_error_and_a_module_not_found_error():
    assert issubclass(ExtraError, TabardError)
    assert issubclass(ExtraError, ModuleNotFoundError)


def test_the_message_for_a_missing_extra_names_the_install_command():
    assert missing("a chart needs V8", "charts") == 'a chart needs V8: pip install "tabard[charts]"'


@pytest.mark.parametrize("error", ERRORS, ids=lambda error: error.__name__)
def test_each_error_is_a_library_error_and_a_value_error(error):
    assert issubclass(error, TabardError)
    assert issubclass(error, ValueError)


@pytest.mark.parametrize(
    ("value", "allowed", "closest"),
    [
        pytest.param(
            "warn", ["info", "success", "warning", "danger"], "'warning'", id="a misspelling names the closest"
        ),
        pytest.param("primry", ["primary", "secondary"], "'primary'", id="a dropped letter names the closest"),
        pytest.param("zebra", ["info", "success", "warning", "danger"], None, id="nothing close names none"),
    ],
)
def test_the_message_names_the_argument_the_value_every_allowed_value_and_the_closest(value, allowed, closest):
    message = unknown("kind", value, allowed)
    assert message.startswith(f"kind {value!r} is not one of")
    assert all(repr(choice) in message for choice in allowed)
    if closest is None:
        assert "did you mean" not in message
    else:
        assert message.endswith(f"did you mean {closest}?")


def test_with_no_allowed_value_the_message_says_there_is_none():
    assert unknown("label", "fig:typo", []) == "label 'fig:typo' matches nothing: there is no label to choose from"


@pytest.mark.parametrize(
    ("count", "listed"),
    [pytest.param(50, True, id="fifty values are listed"), pytest.param(51, False, id="more are counted")],
)
def test_a_long_list_of_allowed_values_is_counted_not_listed(count, listed):
    allowed = [f"icon-{number}" for number in range(count)]
    message = unknown("icon", "icon-7x", allowed)
    assert ("'icon-42'" in message) == listed
    assert (f"is not one of the {count} allowed" in message) != listed
    assert message.endswith("did you mean 'icon-7'?")
