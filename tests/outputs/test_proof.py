"""A document's pages as HTML (`outputs.proof`), through `Document.save`: what the page may load.

Oracle: html5lib, strict (the WHATWG parsing algorithm; every parse error fails).
"""

import tabard as tb


def test_the_page_loads_nothing_from_the_network(tmp_path, page):
    cards = tb.Document("Business cards")
    cards.page(layout="card-front", name="Ana Berg", role="Harbour Master")
    cards.save(tmp_path / "cards.html")
    saved = page(tmp_path / "cards.html")
    assert [address for address in saved.addresses if not address.startswith(("#", "data:"))] == []
    # nor can a picture's CSS make it: the page's policy lets it load only its own text and data: URIs
    assert saved.policy["default-src"] == {"'none'"}
    assert set().union(*saved.policy.values()) <= {"'none'", "'unsafe-inline'", "'unsafe-eval'", "data:"}
