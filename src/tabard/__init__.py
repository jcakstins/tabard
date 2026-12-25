"""tabard: your brand on every page, slide, chart and diagram, from a few lines of Python (docs/design.md)."""

from importlib import metadata

from .blocks import (
    Card,
    Cell,
    Columns,
    Equation,
    FigureBlock,
    Image,
    Marker,
    Metric,
    Metrics,
    Note,
    PageBreak,
    References,
    Table,
    card,
    cell,
    columns,
    equation,
    figure,
    image,
    marker,
    metric,
    metrics,
    note,
    page_break,
    references,
    table,
)
from .brand import Brand
from .charts import chart
from .deck import Deck
from .diagram import Diagram
from .document import Document
from .drawing import DataTable, Drawing, Figure
from .embed import Embed, embed
from .errors import (
    BrandError,
    CitationError,
    ExtraError,
    FontError,
    InternalError,
    InvalidError,
    MarkdownError,
    MathError,
    TabardError,
    TypesetError,
)
from .formats import FORMATS
from .problems import Problem, Problems
from .report import Report

__version__ = metadata.version("tabard")

__all__ = [
    "FORMATS",
    "Brand",
    "BrandError",
    "Card",
    "Cell",
    "CitationError",
    "Columns",
    "DataTable",
    "Deck",
    "Diagram",
    "Document",
    "Drawing",
    "Embed",
    "Equation",
    "ExtraError",
    "Figure",
    "FigureBlock",
    "FontError",
    "Image",
    "InternalError",
    "InvalidError",
    "MarkdownError",
    "Marker",
    "MathError",
    "Metric",
    "Metrics",
    "Note",
    "PageBreak",
    "Problem",
    "Problems",
    "References",
    "Report",
    "TabardError",
    "Table",
    "TypesetError",
    "__version__",
    "card",
    "cell",
    "chart",
    "columns",
    "embed",
    "equation",
    "figure",
    "image",
    "marker",
    "metric",
    "metrics",
    "note",
    "page_break",
    "references",
    "table",
]
