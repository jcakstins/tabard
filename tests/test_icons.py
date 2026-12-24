"""The Lucide icons by name: each is shapes of SVG's own, every one with attributes to draw it by."""

import pytest

from tabard.icons import lucide

SHAPES = {"path", "rect", "circle", "ellipse", "line", "polyline", "polygon"}


@pytest.mark.parametrize("name", sorted(lucide()))
def test_an_icon_is_svg_shapes_each_with_attributes(name):
    shapes = lucide()[name]
    assert shapes
    assert {tag for tag, _ in shapes} <= SHAPES
    assert all(attributes for _, attributes in shapes)
