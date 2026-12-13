"""PNG pages of a PDF, PowerPoint or Word file (or template), to look at without Office (`tabard preview`).

A PDF (tabard's or any program's) is drawn by the core (`engine.preview`). A .pptx or .docx (a .potx or .dotx as the
document it makes) is first printed to PDF by
the first Office reader found on PATH: LibreOffice (`soffice`), else Quick Look (`qlmanage`, macOS) draws its first
page only, else LibreOffice in Docker when its image (`IMAGE`) is already pulled (nothing is downloaded); with none, an
`InvalidError` says what to install. Nothing reaches the network.

Dependency direction: under `cli`. It imports `engine` (the drawing), `outputs.paged` (the PNG resolution) and `errors`.
"""

import shutil
import subprocess
import tempfile
from pathlib import Path

from . import engine
from .errors import InvalidError
from .outputs.paged import PNG_PPI

IMAGE = "gotenberg/gotenberg:8.17.3"
"""LibreOffice 24.8 in Docker, pinned: the image tabard's Office files are checked with (`tools/check_office.py`)."""

TEMPLATES = {".potx": ".pptx", ".dotx": ".docx"}
"""The Office templates, each the same file as the document it makes with another type: a reader prints a copy named
as the document."""
OFFICE = (".pptx", ".docx", *TEMPLATES)
"""The Office files a reader prints to PDF first."""

DEADLINE = 60.0
"""Seconds a reader (LibreOffice, Quick Look, Docker) may take to print an Office file: past it `preview` stops it and
raises an `InvalidError`. LibreOffice prints a file in a few seconds, its first start included; Quick Look on a Mac can
run for minutes on a PowerPoint or Word file and print nothing."""

INSTALL = (
    "no Office reader found to draw it: install LibreOffice (https://www.libreoffice.org; on macOS put "
    "/Applications/LibreOffice.app/Contents/MacOS on PATH) so `soffice` runs, or pull the Docker image "
    f"`docker pull {IMAGE}`; or look at the PDF tabard saves of the same document"
)


def preview(
    file: Path, out: Path | None = None, *, ppi: float = PNG_PPI, deadline: float = DEADLINE
) -> tuple[list[Path], str | None]:
    """Draw each page of `file` (.pdf, .pptx, .docx, or a .potx or .dotx template) as `<file name>-1.png`,
    `<file name>-2.png`, ... (`deck.potx-1.png`: the whole name, so `deck.dotx` and `deck.pdf` do not overwrite it)
    in `out` (default: the file's folder), at `ppi` pixels per inch. An Office reader that takes more than `deadline`
    seconds is stopped.

    Returns:
        The PNGs written, in page order, and a note on what they do not show (Quick Look's first page only), or None.

    Raises:
        InvalidError: the file does not exist, is not a PDF, PowerPoint or Word file or template, cannot be read,
            no Office reader is found for it, or the reader does not finish in `deadline` seconds.
    """
    if not file.is_file():
        raise InvalidError(f"{file} is not a file")
    suffix = file.suffix.lower()
    if suffix not in (".pdf", *OFFICE):
        raise InvalidError(
            f"{file}: preview draws .pdf, .pptx, .docx, .potx and .dotx files, not {suffix or 'a file without one'}"
        )
    folder = file.parent if out is None else out
    folder.mkdir(parents=True, exist_ok=True)
    note = None
    if suffix == ".pdf":
        pages = engine.preview(file.read_bytes(), ppi)
    else:
        # in the output folder, not the system's temporary one: Docker Desktop shares the user's folders only
        with tempfile.TemporaryDirectory(dir=folder, prefix=".tabard-preview-") as scratch:
            pages, note = _office(file, Path(scratch), ppi, deadline)
    written = []
    for number, png in enumerate(pages, start=1):
        path = folder / f"{file.name}-{number}.png"
        path.write_bytes(png)
        written.append(path)
    return written, note


def _office(file: Path, scratch: Path, ppi: float, deadline: float) -> tuple[list[bytes], str | None]:
    """The pages of the Office file `file` as PNGs, by the first reader found, working in `scratch`.

    Returns:
        The PNGs and a note on what they do not show, or None.

    Raises:
        InvalidError: no reader is found, the one found writes nothing, or it does not finish in `deadline` seconds.
    """
    copy = scratch / f"{file.stem}{TEMPLATES.get(file.suffix.lower(), file.suffix)}"
    shutil.copyfile(file, copy)
    printed = scratch / f"{file.stem}.pdf"
    soffice = shutil.which("soffice") or shutil.which("libreoffice")
    if soffice is not None:
        # S603: LibreOffice with our own folder and the user's file as one argument each, no shell
        _run(
            [soffice, "--headless", "--convert-to", "pdf", "--outdir", str(scratch), str(copy)], "LibreOffice", deadline
        )
        return _printed(printed, "LibreOffice", ppi), None
    qlmanage = shutil.which("qlmanage")  # Quick Look's command: macOS has it, no other system does
    if qlmanage is not None:
        _run([qlmanage, "-t", "-s", "1600", "-o", str(scratch), str(copy)], "Quick Look", deadline, hint=INSTALL)
        drawn = scratch / f"{copy.name}.png"
        if not drawn.is_file():
            raise InvalidError(f"{file}: Quick Look drew nothing; {INSTALL}")
        note = "Quick Look draws the first page only, as macOS sees it: install LibreOffice to see every page"
        return [drawn.read_bytes()], note
    docker = shutil.which("docker")
    if docker is not None and _run([docker, "image", "inspect", IMAGE], "Docker", deadline, check=False):
        mount = ["--rm", "--network", "none", "-v", f"{scratch}:/work", "-e", "HOME=/tmp", "--entrypoint", "soffice"]
        command = ["--headless", "--convert-to", "pdf", "--outdir", "/work", f"/work/{copy.name}"]
        _run([docker, "run", *mount, IMAGE, *command], "LibreOffice in Docker", deadline)
        note = "LibreOffice in Docker has none of the kit's fonts: it shows substitutes"
        return _printed(printed, "LibreOffice in Docker", ppi), note
    raise InvalidError(f"{file}: {INSTALL}")


def _run(command: list[str], reader: str, deadline: float, *, check: bool = True, hint: str = "") -> bool:
    """Run `command` (a reader's, without a shell) for at most `deadline` seconds and say whether it succeeded.

    Returns:
        True when it exited with 0.

    Raises:
        InvalidError: `check` and it failed, with what it printed; or it did not finish in time, with `hint`.
    """
    try:
        done = subprocess.run(  # noqa: S603  (an argument list of a tool found on PATH and file paths, no shell)
            command, capture_output=True, encoding="utf-8", errors="replace", check=False, timeout=deadline
        )
    except subprocess.TimeoutExpired as error:
        raise InvalidError(f"{reader} did not finish in {deadline:g} s{f': {hint}' if hint else ''}") from error
    if check and done.returncode:
        raise InvalidError(f"{reader} failed ({done.returncode}): {(done.stderr or done.stdout).strip()}")
    return done.returncode == 0


def _printed(pdf: Path, reader: str, ppi: float) -> list[bytes]:
    """The pages of the PDF a reader printed, as PNGs.

    Returns:
        The PNGs.

    Raises:
        InvalidError: it printed none (a reader writes nothing for a file it cannot open).
    """
    if not pdf.is_file():
        raise InvalidError(f"{reader} could not open the file: it printed no PDF")
    return engine.preview(pdf.read_bytes(), ppi)
