"""`tabard preview`: PNG pages of a PDF, drawn by tabard, and of an Office file, printed to PDF by the reader found on
PATH. The readers are the true external boundary: each is a stand-in script on a PATH of the test's own."""

import os
import stat
import struct
import sys
import time
from pathlib import Path

import pytest
from pypdf import PdfReader

import tabard as tb
from tabard.cli import main
from tabard.errors import InvalidError
from tabard.preview import IMAGE, preview

MM_PER_INCH = 25.4


def png_size(path: Path) -> tuple[int, int]:
    """The width and height of a PNG, from its IHDR chunk (PNG specification, 11.2.2), which follows the 8-byte
    signature and the chunk's length and type."""
    data = path.read_bytes()
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    width, height = struct.unpack(">II", data[16:24])
    return width, height


@pytest.fixture
def cards(tmp_path) -> Path:
    """A PDF of a business card's front and back, 85 by 55 mm."""
    document = tb.Document("Cards")
    document.page(layout="card-front", name="Ana Berg", role="Harbour Master")
    document.page(layout="card-back", company="Fernhill Harbour")
    path = tmp_path / "cards.pdf"
    assert document.save(path) == []
    return path


@pytest.fixture
def readers(tmp_path, monkeypatch, cards):
    """`readers(*names)` puts stand-ins for those readers, and nothing else, on PATH. A stand-in `soffice` or `docker
    run` prints `cards` as the PDF of the file it is given; `qlmanage` draws a PNG; `docker image inspect` finds the
    image."""
    folder = tmp_path / "bin"
    folder.mkdir()
    monkeypatch.setenv("PATH", str(folder))

    def install(*names: str) -> None:
        for name in names:
            code = STAND_IN.format(pdf=str(cards), name=name)
            if os.name == "nt":  # Windows runs no shebang script: a batch file on PATH runs the Python one
                (folder / f"{name}.py").write_text(code, encoding="utf-8")
                (folder / f"{name}.cmd").write_text(f'@"{sys.executable}" "%~dp0{name}.py" %*\n', encoding="utf-8")
                continue
            script = folder / name
            script.write_text(f"#!{sys.executable}\n{code}", encoding="utf-8")
            script.chmod(script.stat().st_mode | stat.S_IEXEC)

    return install


STAND_IN = """\
import shutil, sys
from pathlib import Path
args = sys.argv[1:]
if "{name}" == "qlmanage":
    out, file = Path(args[args.index("-o") + 1]), Path(args[-1])
    shutil.copyfile(Path({pdf!r}).with_name("cards.pdf-1.png"), out / f"{{file.name}}.png")
elif "{name}" == "docker" and args[:2] == ["image", "inspect"]:
    sys.exit(0)
else:
    if "{name}" == "docker":
        out, file = Path(args[args.index("-v") + 1].rsplit(":", 1)[0]), Path(args[-1])
    else:
        out, file = Path(args[args.index("--outdir") + 1]), Path(args[-1])
    if file.suffix not in (".docx", ".pptx"):  # a reader opens an Office file by its suffix
        sys.exit(1)
    shutil.copyfile({pdf!r}, out / f"{{file.stem}}.pdf")
"""


def test_a_pdf_is_drawn_a_png_per_page_at_its_size(cards, tmp_path):
    written, note = preview(cards, tmp_path / "out", ppi=96)
    assert [path.name for path in written] == ["cards.pdf-1.png", "cards.pdf-2.png"]
    assert note is None
    pixels = (round(85 / MM_PER_INCH * 96), round(55 / MM_PER_INCH * 96))
    for path in written:
        assert png_size(path) == pytest.approx(pixels, abs=1)


def test_every_page_of_a_longer_pdf_is_drawn(tmp_path):
    report = tb.Report("Pages")
    report.add(*(f"## Part {n}\n\n{'Words in a line. ' * 60}" for n in range(6)))
    path = tmp_path / "report.pdf"
    report.save(path)
    written, _ = preview(path)
    assert len(written) == len(PdfReader(path).pages) > 1
    assert all(found.parent == tmp_path for found in written)


@pytest.mark.parametrize(
    ("name", "content", "said"),
    [
        pytest.param("broken.pdf", b"not a pdf", "not a PDF", id="a file that is not a PDF"),
        pytest.param("notes.txt", b"text", ".txt", id="a kind it does not draw"),
    ],
)
def test_a_file_it_cannot_draw_is_refused(name, content, said, tmp_path):
    path = tmp_path / name
    path.write_bytes(content)
    with pytest.raises(InvalidError, match=said):
        preview(path)


def test_a_missing_file_is_refused(tmp_path):
    with pytest.raises(InvalidError, match=r"missing\.pdf"):
        preview(tmp_path / "missing.pdf")


@pytest.mark.parametrize(
    ("installed", "note"),
    [
        pytest.param(("soffice", "qlmanage", "docker"), None, id="LibreOffice first"),
        pytest.param(("libreoffice",), None, id="LibreOffice by its other name"),
        pytest.param(("docker",), "substitutes", id="LibreOffice in Docker, its image already pulled"),
    ],
)
def test_an_office_file_is_printed_by_the_first_reader_found(installed, note, readers, tmp_path):
    readers(*installed)
    deck = tmp_path / "deck.pptx"
    deck.write_bytes(b"an Office file")
    written, said = preview(deck, tmp_path / "out")
    assert [path.name for path in written] == ["deck.pptx-1.png", "deck.pptx-2.png"]
    assert (said is None) if note is None else (note in str(said))
    assert [path.name for path in (tmp_path / "out").iterdir() if not path.name.endswith(".png")] == []


@pytest.mark.parametrize("reader", ["soffice", "docker"])
@pytest.mark.parametrize("suffix", [".dotx", ".potx"])
def test_a_template_is_drawn_as_the_document_it_makes(suffix, reader, readers, tmp_path):
    """A Word or PowerPoint template is the same file as its document with another type: previewed as one."""
    readers(reader)
    template = tmp_path / f"brand{suffix}"
    template.write_bytes(b"an Office template")
    written, _ = preview(template, tmp_path / "out")
    assert [path.name for path in written] == [f"brand{suffix}-1.png", f"brand{suffix}-2.png"]
    assert template.read_bytes() == b"an Office template"


def test_quick_look_draws_the_first_page_and_says_so(readers, tmp_path, cards):
    preview(cards)  # cards.pdf-1.png: the picture the stand-in Quick Look draws
    readers("qlmanage", "docker")
    report = tmp_path / "report.docx"
    report.write_bytes(b"an Office file")
    written, note = preview(report, tmp_path / "out")
    assert [path.name for path in written] == ["report.docx-1.png"]
    assert "first page only" in str(note)


def test_a_template_and_a_document_of_one_name_keep_each_its_own_pngs(readers, tmp_path):
    """`x.potx` and `x.dotx` (or `x.pdf` and `x.pptx`) are different files: a PNG is named from the whole file name."""
    readers("soffice")
    for name in ("brand.potx", "brand.pptx"):
        (tmp_path / name).write_bytes(b"an Office file")
    drawn = [path.name for name in ("brand.potx", "brand.pptx") for path in preview(tmp_path / name)[0]]
    assert drawn == ["brand.potx-1.png", "brand.potx-2.png", "brand.pptx-1.png", "brand.pptx-2.png"]


def test_a_reader_that_hangs_is_given_up_on_naming_what_to_install(tmp_path, monkeypatch):
    """Quick Look on a Mac without LibreOffice can run for minutes on an Office file and print nothing: `preview`
    waits its `deadline`, then fails, naming the reader and what to install, and leaves no scratch folder."""
    folder = tmp_path / "bin"
    folder.mkdir()
    # on Windows a batch loop: cmd.exe is then the whole process, so stopping it frees the pipes (a child would not)
    if os.name == "nt":
        (folder / "qlmanage.cmd").write_text("@echo off\n:wait\ngoto wait\n", encoding="utf-8")
    else:
        hang = folder / "qlmanage"
        hang.write_text(f"#!{sys.executable}\nimport time\ntime.sleep(60)\n", encoding="utf-8")
        hang.chmod(hang.stat().st_mode | stat.S_IEXEC)
    monkeypatch.setenv("PATH", str(folder))
    deck = tmp_path / "deck.potx"
    deck.write_bytes(b"an Office file")
    started = time.monotonic()
    with pytest.raises(InvalidError, match=r"Quick Look did not finish in 1 s.*install LibreOffice"):
        preview(deck, tmp_path / "out", deadline=1)
    assert time.monotonic() - started < 30
    assert list((tmp_path / "out").iterdir()) == []


def test_without_a_reader_it_says_what_to_install(readers, tmp_path):
    readers()
    deck = tmp_path / "deck.pptx"
    deck.write_bytes(b"an Office file")
    with pytest.raises(InvalidError, match="install LibreOffice"):
        preview(deck)


def test_the_command_prints_each_png_and_the_note(readers, tmp_path, cards, capsys):
    preview(cards)
    readers("qlmanage")
    deck = tmp_path / "deck.pptx"
    deck.write_bytes(b"an Office file")
    assert main(["preview", str(deck), "--out", str(tmp_path / "out")]) == 0
    printed = capsys.readouterr()
    assert printed.out.splitlines() == [str(tmp_path / "out" / "deck.pptx-1.png")]
    assert "first page only" in printed.err


def test_the_command_refuses_without_a_traceback(tmp_path, capsys):
    assert main(["preview", str(tmp_path / "missing.pdf")]) == 1
    assert capsys.readouterr().err.startswith("tabard: ")


def test_the_cli_guide_names_the_docker_image_the_preview_uses():
    """The image is the one `preview` looks for, so a user who pulls what the guide names is found by it."""
    guide = Path(__file__).resolve().parents[1] / "docs" / "guides" / "cli.md"
    assert IMAGE in guide.read_text(encoding="utf-8")
