"""A problem is a value: frozen, equal by its fields, one readable line."""

import dataclasses

import pytest

from tabard import Problem

OVERFLOW = Problem("text overflows", "slide 3", "needs 714 pt, has 406 pt")


def test_a_problem_reads_as_one_line_naming_where_what_and_why():
    assert str(OVERFLOW) == "slide 3: text overflows (needs 714 pt, has 406 pt)"


def test_problems_with_the_same_fields_are_equal_and_others_are_not():
    assert Problem("text overflows", "slide 3", "needs 714 pt, has 406 pt") == OVERFLOW
    assert Problem("text overflows", "slide 4", "needs 714 pt, has 406 pt") != OVERFLOW


def test_a_problem_cannot_be_changed():
    with pytest.raises(dataclasses.FrozenInstanceError):
        OVERFLOW.where = "slide 4"  # type: ignore[misc]  # the point: a frozen field refuses assignment
