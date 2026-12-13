"""What a document is given, as blocks: a string is Markdown, whose pipe tables become tables and whose ```mermaid
fences become Mermaid diagrams.

Dependency direction: between `diagram` (it draws the Mermaid) and `pages`; the assemble layer (`report`) imports it.
"""

from .blocks import Block, CodeBlock, as_block, figure, markdown_parts
from .diagram import Diagram

__all__ = ["as_blocks"]


def as_blocks(item: object) -> tuple[Block, ...]:
    """`item` as the blocks it holds: a string cut at its pipe tables (`table(..., markdown=True)`) and its ```mermaid
    fences (`figure(Diagram.from_mermaid(...))`), the prose between them as text; anything else as `as_block` has it.

    >>> [type(block).__name__ for block in as_blocks("Before.\\n\\n| a | b |\\n|---|---|\\n| 1 | 2 |")]
    ['Text', 'Table']

    Returns:
        The blocks, in order; none for a blank string.

    Raises:
        TypeError: anything but a block, a string, a chart or a figure.
        InvalidError: a table inside a list or a quote; a chart reading its data from a URL.
        MarkdownError: a string holds a Markdown image.
    """
    if not isinstance(item, str):
        return (as_block(item),)
    return tuple(
        figure(Diagram.from_mermaid(part.code)) if isinstance(part, CodeBlock) else part
        for part in markdown_parts(item)
    )
