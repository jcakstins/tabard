"""tabard: your brand on every page, slide, chart and diagram, from a few lines of Python (docs/design.md)."""

from importlib import metadata

from .blocks import card, cell, columns, figure, image, metric, metrics, note, page_break, table
from .brand import Brand
from .charts import chart
from .deck import Deck
from .diagram import Diagram
from .document import Document
from .drawing import DataTable, Drawing, Figure
from .embed import Embed, embed
from .errors import BrandError, ExtraError, FontError, InvalidError, MarkdownError, TabardError, TypesetError
from .formats import FORMATS
from .problems import Problem, Problems
from .report import Report

__version__ = metadata.version("tabard")

__all__ = [
    "FORMATS",
    "Brand",
    "BrandError",
    "DataTable",
    "Deck",
    "Diagram",
    "Document",
    "Drawing",
    "Embed",
    "ExtraError",
    "Figure",
    "FontError",
    "InvalidError",
    "MarkdownError",
    "Problem",
    "Problems",
    "Report",
    "TabardError",
    "TypesetError",
    "__version__",
    "card",
    "cell",
    "chart",
    "columns",
    "embed",
    "figure",
    "image",
    "metric",
    "metrics",
    "note",
    "page_break",
    "table",
]
