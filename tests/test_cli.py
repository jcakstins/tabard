"""The command line: what it prints and writes, and the exit codes it promises. Each command runs through `main(argv)`
in a scratch working folder; a written script runs as a user would run it."""

import itertools
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import cast, get_args

import pytest
from PIL import Image as PILImage

import tabard as tb
from tabard import Brand, __version__
from tabard.brand import BUILT_IN, ColorRole
from tabard.cli import main

FONTS = Path(__file__).parent / "fonts"
THEME = Brand.load("tabard")


@pytest.fixture(autouse=True)
def in_scratch(tmp_path, monkeypatch):
    """Every command runs in an empty working folder."""
    monkeypatch.chdir(tmp_path)


def test_no_arguments_print_the_help(capsys):
    assert main([]) == 0
    assert capsys.readouterr().out.startswith("usage: tabard")


def test_an_unknown_option_is_a_usage_error(capsys):
    with pytest.raises(SystemExit) as stopped:
        main(["--nowhere"])
    assert stopped.value.code == 2
    assert "unrecognized arguments: --nowhere" in capsys.readouterr().err


def test_the_version_flag_prints_the_package_version(capsys):
    with pytest.raises(SystemExit) as stopped:
        main(["--version"])
    assert stopped.value.code == 0
    assert capsys.readouterr().out.strip() == f"tabard {__version__}"


def test_python_dash_m_runs_the_same_command():
    done = subprocess.run(
        [sys.executable, "-m", "tabard", "--version"],
        capture_output=True,
        encoding="utf-8",
        check=False,
    )
    assert (done.returncode, done.stdout) == (0, f"tabard {__version__}\n")


# --- tabard brand init ------------------------------------------------------------------------------------------------

UNCOMMENT = re.compile(r"^#(?=[\[a-z])", re.MULTILINE)
"""A commented-out key or table header: a '#' right before it (a description has a space after its '#')."""


ELEMENTS = ("text", "code", "table", "note", "metric", "card", "cover", "running", "diagram", "slide", "motion")


def looks(brand: Brand) -> dict[str, object]:
    """Everything a brand decides about the look, through its public calls."""
    modes = brand.modes
    return {
        "colors": {
            (role, mode): brand.color(role, mode) for role in (*get_args(ColorRole), "series") for mode in modes
        },
        "sizes": {
            (element, medium): brand.size(element, medium)
            for element in ("title", "heading", "body", "caption", "label", "table", "minimum")
            for medium in ("page", "slide")
        },
        "spaces": {
            (name, medium): brand.space(name, medium)
            for name in ("margin", "gap", "section", "pad", "cell", "radius", "rule", "logo")
            for medium in ("page", "slide")
        },
        "styles": {
            (element, mode, medium): brand.style(element, mode, medium)
            for element in ELEMENTS
            for mode in modes
            for medium in ("page", "slide")
        },
        "page": brand.page,
        "fonts": [brand.font(role) for role in ("heading", "body", "mono")],
    }


def test_brand_init_writes_a_kit_that_loads_as_it_is(tmp_path, capsys):
    assert main(["brand", "init", "acme"]) == 0
    assert str(Path("acme") / "tabard.toml") in capsys.readouterr().out  # a path as this system writes it
    brand = Brand.load(tmp_path / "acme")
    assert (brand.name, brand.modes, brand.color("primary")) == ("acme", ("light",), THEME.color("primary"))
    assert brand.font("body") == THEME.font("body")


def test_brand_init_comments_out_each_default_so_setting_every_one_changes_nothing(tmp_path):
    """With a primary of its own (green, apart from the theme's ink text), a role written under the wrong key would
    show as another colour."""
    main(["brand", "init", "acme"])
    toml = tmp_path / "acme" / "tabard.toml"
    text = toml.read_text(encoding="utf-8").replace(f'primary = "{THEME.color("primary")}"', 'primary = "#0B6E4F"')
    toml.write_text(text, encoding="utf-8")
    written = Brand.load(tmp_path / "acme")
    assert written.color("primary") == "#0B6E4F"
    assert len(UNCOMMENT.findall(text)) > 100
    toml.write_text(UNCOMMENT.sub("", text), encoding="utf-8")
    uncommented = Brand.load(tmp_path / "acme")
    assert looks(uncommented) == looks(written)


def test_brand_init_defaults_are_the_built_in_theme_s(tmp_path):
    main(["brand", "init", "acme"])
    kit, theme = looks(Brand.load(tmp_path / "acme")), looks(THEME)
    assert {part: kit[part] for part in ("sizes", "spaces", "page", "fonts")} == {
        part: theme[part] for part in ("sizes", "spaces", "page", "fonts")
    }


def test_brand_init_describes_every_key_it_comments_out(tmp_path):
    """A key of [layout], [derive] or an element's style has its description right above it; [type] and [space] say
    what their keys are once, above the section."""
    main(["brand", "init", "acme"])
    lines = (tmp_path / "acme" / "tabard.toml").read_text(encoding="utf-8").splitlines()
    section, bare = "", []
    for above, line in itertools.pairwise(lines):
        if line.startswith("#["):
            section = line
        elif re.match(r"#[a-z][a-z-]* = ", line) and not above.startswith("# "):
            bare.append(f"{section} {line}")
    assert [key for key in bare if not key.startswith(("#[type", "#[space"))] == []
    assert len(bare) < len(UNCOMMENT.findall("\n".join(lines))) / 2


def test_brand_init_never_overwrites_a_kit(tmp_path, capsys):
    (tmp_path / "acme").mkdir()
    (tmp_path / "acme" / "tabard.toml").write_text("mine", encoding="utf-8")
    assert main(["brand", "init", "acme"]) == 1
    assert (tmp_path / "acme" / "tabard.toml").read_text(encoding="utf-8") == "mine"
    assert "exists" in capsys.readouterr().err


@pytest.mark.parametrize("theme", ["tabard", "larchmere"])
def test_brand_init_from_a_theme_copies_it_under_the_folders_name(theme, tmp_path):
    assert main(["brand", "init", "acme", "--from", theme]) == 0
    kit, original = Brand.load(tmp_path / "acme"), Brand.load(theme)
    assert kit.name == "acme"
    assert {part: value for part, value in looks(kit).items() if part != "fonts"} == {
        part: value for part, value in looks(original).items() if part != "fonts"
    }
    assert [kit.font(role).family for role in ("heading", "body")] == [
        original.font(role).family for role in ("heading", "body")
    ]
    assert list(kit.layouts) == list(original.layouts)


def test_brand_init_from_a_theme_copies_the_built_in_page_layouts_to_edit_in_the_kit(tmp_path):
    """One way to change a built-in page layout: copy it into the kit and edit the copy. The copy reads as the built-in
    did, and an edit to it (the headline's size) is what the kit draws."""
    assert main(["brand", "init", "acme", "--from", "tabard"]) == 0
    built_in = Brand.load("tabard").pages
    kit = Brand.load(tmp_path / "acme")
    copied = {path.stem for path in (tmp_path / "acme" / "layouts").glob("*.toml")}
    assert {"flyer", "invoice", "social-square", "social-story", "card-front", "letter"} <= copied
    assert built_in.keys() <= copied
    assert kit.pages.keys() == built_in.keys()
    assert kit.pages["social-square"].areas["headline"].points == built_in["social-square"].areas["headline"].points
    file = tmp_path / "acme" / "layouts" / "social-square.toml"
    file.write_text(file.read_text(encoding="utf-8").replace("size = 92", "size = 60"), encoding="utf-8")
    assert Brand.load(tmp_path / "acme").pages["social-square"].areas["headline"].points == 60


def test_a_copied_card_layout_draws_the_kit_logo_its_logo_key_names(tmp_path):
    """Which logo a page draws is a layout's choice: copy the card into the kit and name the logo in its logo area
    (`logo = "mark"`), instead of the kit's first."""
    assert main(["brand", "init", "acme", "--from", "tabard"]) == 0
    kit = tmp_path / "acme"
    (kit / "logos").mkdir()
    for name, color, width in (("full", "#FF0000", 200), ("mark", "#0000FF", 40)):
        svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} 40">'
        svg += f'<rect width="{width}" height="40" fill="{color}"/></svg>'
        (kit / "logos" / f"{name}.svg").write_text(svg, encoding="utf-8")
    with (kit / "tabard.toml").open("a", encoding="utf-8") as file:
        file.write('\n[logos]\nfull = "logos/full.svg"\nmark = "logos/mark.svg"\n')

    def colors_drawn() -> set[tuple[int, int, int]]:
        cards = tb.Document("Cards", brand=kit)
        cards.page(layout="card-front", name="Ana Berg")
        assert cards.save(tmp_path / "card.png") == []
        with PILImage.open(tmp_path / "card-1.png") as card:
            return {
                cast(tuple[int, int, int], rgb) for _, rgb in card.convert("RGB").getcolors(maxcolors=1_000_000) or ()
            }

    assert (255, 0, 0) in colors_drawn()
    assert (0, 0, 255) not in colors_drawn()
    layout = kit / "layouts" / "card-front.toml"
    layout.write_text(
        layout.read_text(encoding="utf-8").replace('takes = "logo"\n', 'takes = "logo"\nlogo = "mark"\n', 1),
        encoding="utf-8",
    )
    assert (0, 0, 255) in colors_drawn()
    assert (255, 0, 0) not in colors_drawn()


@pytest.mark.parametrize(
    ("argv", "says"),
    [
        pytest.param(["--from", "larchmre"], "did you mean 'larchmere'", id="an unknown theme names the closest"),
        pytest.param(["--from", "altmatt"], "not empty", id="a folder with files in it is refused"),
    ],
)
def test_brand_init_from_a_theme_refuses_what_it_cannot_do(argv, says, tmp_path, capsys):
    (tmp_path / "acme").mkdir()
    (tmp_path / "acme" / "notes.txt").write_text("mine", encoding="utf-8")
    assert main(["brand", "init", "acme", *argv]) == 1
    assert says in capsys.readouterr().err
    assert [path.name for path in (tmp_path / "acme").iterdir()] == ["notes.txt"]


# --- tabard brand check -----------------------------------------------------------------------------------------------


def test_brand_check_draws_the_built_in_theme_a_page_and_a_slide_per_layout_in_each_mode(tmp_path, capsys, pdf_text):
    assert main(["brand", "check", "tabard", "--out", "out/specimen.pdf"]) == 0
    assert "no problems" in capsys.readouterr().out
    layouts = Brand.load().layouts
    stills = [layout for layout in Brand.load().pages.values() if not layout.flows]  # a document's pages
    pages = pdf_text(tmp_path / "out" / "specimen.pdf", pages=True)
    assert len(pages) == 2 * (2 + len(layouts) + len(stills))  # a cover, a page, a slide per layout, a page per still
    for mode, (cover, page, *rest) in zip(
        ("light", "dark"), (pages[: len(pages) // 2], pages[len(pages) // 2 :]), strict=True
    ):
        assert f"Specimen, {mode} mode" in cover
        for text in ("A heading", "A danger note.", "A card", "Region", "a code block", "highlighted link"):
            assert text in page
        slides, samples = rest[: len(layouts)], rest[len(layouts) :]
        for layout, slide in zip(layouts.values(), slides, strict=True):  # a title names its layout
            shown = [layout.name] if "title" in layout.areas else []
            shown += [area.prompt for area in layout.areas.values() if area.takes == "text"]
            assert [words for words in shown if words not in slide] == [], layout.name
        for layout, sample in zip(stills, samples, strict=True):  # each text area shows its prompt or its own text
            shown = [area.text or area.prompt for area in layout.areas.values() if area.takes == "text"]
            assert [words for words in shown if words not in sample] == [], layout.name


@pytest.mark.parametrize("theme", list(BUILT_IN))
def test_every_built_in_theme_passes_its_check(theme, capsys):
    assert main(["brand", "check", theme, "--out", "specimen.pdf"]) == 0
    assert "no problems" in capsys.readouterr().out


@pytest.mark.parametrize("theme", list(BUILT_IN))
def test_brand_check_without_v8_checks_the_rest_and_says_diagrams_were_not(theme, tmp_path):
    # a fresh process: V8 not installed, as a user without the extra has it (its import fails)
    argv = ["brand", "check", theme, "--out", "specimen.pdf"]
    script = f"import sys\nsys.modules['py_mini_racer'] = None\nfrom tabard.cli import main\nsys.exit(main({argv}))"
    done = subprocess.run(
        [sys.executable, "-c", script], cwd=tmp_path, capture_output=True, text=True, encoding="utf-8", check=False
    )
    assert done.returncode == 0, done.stderr
    assert 'diagrams not checked: pip install "tabard[diagrams]"' in done.stderr
    assert "no problems" in done.stdout
    assert "Traceback" not in done.stderr


def test_brand_check_draws_a_kit_folders_specimen_into_that_folder_and_says_where(tmp_path, capsys):
    main(["brand", "init", "kits/acme"])
    assert main(["brand", "check", "kits/acme"]) == 0
    assert (tmp_path / "kits" / "acme" / "specimen.pdf").is_file()
    assert not (tmp_path / "specimen.pdf").exists()
    assert str(Path("kits") / "acme" / "specimen.pdf") in capsys.readouterr().out


def test_brand_check_of_a_kit_by_name_needs_out(tmp_path, capsys):
    assert main(["brand", "check", "tabard"]) == 1
    assert "--out" in capsys.readouterr().err
    assert list(tmp_path.iterdir()) == []


def test_brand_check_draws_a_light_only_kit_in_the_light_mode_only(tmp_path, pdf_text):
    main(["brand", "init", "acme"])
    assert main(["brand", "check", "acme"]) == 0
    cover, _, *rest = pdf_text(tmp_path / "acme" / "specimen.pdf", pages=True)
    assert "Specimen, light mode" in cover
    assert len(rest) == len(Brand.load().layouts) + len([one for one in Brand.load().pages.values() if not one.flows])


def test_brand_check_fails_a_kit_whose_graphics_are_faint_and_names_each_colour(light_only_kit, tmp_path, capsys):
    kit = light_only_kit(tmp_path / "faint")  # a pale ground and a series of three light colours: 2.56, 1.97, 2.45:1
    text = (kit / "tabard.toml").read_text(encoding="utf-8")
    (kit / "tabard.toml").write_text(
        text.replace(
            "[colors.light]\n", '[colors.light]\nbackground = "#F3F4F7"\nseries = ["#1BAF7A", "#EDA100", "#E87BA4"]\n'
        ),
        encoding="utf-8",
    )
    assert main(["brand", "check", str(kit)]) == 1
    seen = capsys.readouterr()
    assert [color in seen.err for color in ("#1BAF7A", "#EDA100", "#E87BA4")] == [True, True, True]
    assert seen.err.count("has contrast") == 3
    assert "3 problems" in seen.out
    assert (kit / "specimen.pdf").is_file()


def test_brand_check_names_every_problem_of_a_broken_kit(tmp_path, capsys):
    (tmp_path / "broken").mkdir()
    (tmp_path / "broken" / "tabard.toml").write_text(
        'name = "Broken"\n[colors.light]\nprimary = "red"\n[table]\nsize = "huge"\n[logo]\n', encoding="utf-8"
    )
    assert main(["brand", "check", "broken"]) == 1
    err = capsys.readouterr().err
    assert "3 problems" in err
    for named in ("colors.light.primary 'red'", "table.size 'huge'", "key 'logo'"):
        assert named in err
    assert "Traceback" not in err
    assert not (tmp_path / "specimen.pdf").exists()


def test_brand_check_names_each_page_layout_area_below_the_kits_print_minimum(tmp_path, capsys):
    main(["brand", "init", "acme"])
    with (tmp_path / "acme" / "tabard.toml").open("a", encoding="utf-8") as toml:
        toml.write("\n[print]\nminimum = 30\n")  # larger than any size a card's areas set
    assert main(["brand", "check", "acme"]) == 1
    err = capsys.readouterr().err
    assert "text is smaller than the print minimum" in err
    assert "[print] minimum is 30 pt" in err


def test_brand_check_names_a_variable_font_drawn_at_the_wrong_weight(tmp_path, capsys):
    main(["brand", "init", "acme"])
    (tmp_path / "acme" / "fonts").mkdir()
    shutil.copyfile(FONTS / "figtree" / "Figtree[wght].ttf", tmp_path / "acme" / "fonts" / "Sans.ttf")
    with (tmp_path / "acme" / "tabard.toml").open("a", encoding="utf-8") as toml:
        toml.write('\n[fonts]\nbody = "fonts/Sans.ttf"\n')
    assert main(["brand", "check", "acme"]) == 1
    assert "fonts/Sans.ttf is a variable font whose default weight is 300" in capsys.readouterr().err
