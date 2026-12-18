"""What `tabard help` and `tabard example` print: the recipes (the same text the plugin's skill carries, every script in
them running clean), a kit's sizes, and a script per kind of document that runs as printed in every built-in theme."""

import contextlib
import inspect
import io
import re
import runpy
import tokenize
from pathlib import Path

import pytest

import tabard as tb
from tabard import Brand
from tabard.cli import main

ROOT = Path(__file__).resolve().parents[1]
RECIPES = ROOT / "src" / "tabard" / "recipes"
PLUGIN = ROOT / "plugin" / "skills" / "using-tabard" / "recipes"
TOPICS = sorted(path.stem for path in RECIPES.glob("*.md") if path.stem != "start")
KINDS = [
    "report",
    "paper",
    "two-column-paper",
    "equations",
    "deck",
    "letter",
    "invoice",
    "card",
    "postcard",
    "badge",
    "certificate",
    "poster",
    "flyer",
    "social",
]
THEMES = ["tabard", "larchmere", "altmatt", "moraine", "sunmoth"]


@pytest.fixture(autouse=True)
def in_scratch(tmp_path, monkeypatch):
    """Every command and script runs in an empty working folder."""
    monkeypatch.chdir(tmp_path)


def test_help_without_a_topic_prints_the_start_page_naming_every_topic(capsys):
    assert main(["help"]) == 0
    start = capsys.readouterr().out
    assert start.startswith("# tabard: start here")
    assert all(topic in start for topic in [*TOPICS, "sizes"])


def test_help_without_a_topic_lists_each_page_layout_of_the_kit_and_what_it_is_for(capsys):
    """A layout a user may pick (`Document(layout=...)`, a report's `layout=`) is found from `tabard help`, with the
    description its file gives, in the kit given (`--kit`), its own layouts included."""
    assert main(["help", "--kit", "tabard"]) == 0
    start = capsys.readouterr().out
    pages = Brand.load("tabard").pages
    assert pages
    assert all(f"`{name}`: {layout.description}" in start for name, layout in pages.items())


@pytest.mark.parametrize("topic", TOPICS)
def test_help_prints_a_topic_s_recipe(topic, capsys):
    assert main(["help", topic]) == 0
    assert capsys.readouterr().out == (RECIPES / f"{topic}.md").read_text(encoding="utf-8")


def test_help_of_an_unknown_topic_names_the_topics(capsys):
    assert main(["help", "cards"]) == 1
    error = capsys.readouterr().err
    assert "'cards'" in error
    assert "card" in error


def test_the_plugin_carries_the_same_recipes():
    """The skill's copy and the package's are one text: a recipe changed in one place only fails here."""
    assert sorted(path.name for path in PLUGIN.glob("*.md")) == sorted(path.name for path in RECIPES.glob("*.md"))
    assert [path.name for path in RECIPES.glob("*.md") if path.read_bytes() != (PLUGIN / path.name).read_bytes()] == []


def test_help_prints_the_skills_start_page_then_the_kits_layouts(capsys):
    """What the skill's `recipes/start.md` says is what `tabard help` prints, so a user who reads the one never meets
    a command the other lacks; the skill folder holds no link (a copy of it into a project would nest)."""
    assert main(["help"]) == 0
    assert capsys.readouterr().out.startswith((PLUGIN / "start.md").read_text(encoding="utf-8"))
    assert [path for path in PLUGIN.parent.rglob("*") if path.is_symlink()] == []


def test_the_skill_points_to_every_recipe_and_the_start_page_to_the_logo_export(capsys):
    """A feature is found where a user looks first: `tabard help` names every recipe and `Brand.save_logos`, and the
    skill's entry page names every recipe file."""
    skill = (PLUGIN.parent / "SKILL.md").read_text(encoding="utf-8")
    assert [topic for topic in TOPICS if f"{topic}.md" not in skill] == []
    assert main(["help"]) == 0
    assert "save_logos" in capsys.readouterr().out


@pytest.mark.parametrize("topic", TOPICS)
def test_every_script_in_a_recipe_runs_with_no_problems(topic, tmp_path, capsys):
    blocks = re.findall(r"```python\n(.*?)```", (RECIPES / f"{topic}.md").read_text(encoding="utf-8"), re.DOTALL)
    for index, code in enumerate(blocks):
        script = tmp_path / f"{topic}-{index}.py"
        script.write_text(code, encoding="utf-8")
        runpy.run_path(str(script), run_name="__main__")
        printed = capsys.readouterr().out
        assert printed.count("no problems") == code.count('or "no problems"'), printed


def _keywords_tabard_takes() -> set[str]:
    """Every keyword a public function or method of `tabard` takes, and every area a built-in layout has (a page's
    areas are keywords of `Document.page` and `Report.place`)."""
    names: set[str] = set()
    for name in tb.__all__:
        exported = getattr(tb, name)
        members = [exported, *(member for _, member in inspect.getmembers(exported, callable))]
        for member in members:
            with contextlib.suppress(TypeError, ValueError):  # a builtin or a type with no signature has no keywords
                names.update(inspect.signature(member).parameters)
    brand = Brand.load("tabard")
    return names | {area for layout in (*brand.pages.values(), *brand.layouts.values()) for area in layout.areas}


@pytest.mark.parametrize("topic", TOPICS)
def test_a_keyword_shown_in_a_recipe_s_comment_or_prose_is_one_tabard_takes(topic):
    """Only a recipe's script lines run, so a keyword in a comment or in backticks (`paper="a4" on tb.Document`) is
    checked here: a name no function takes and no layout has is a recipe that teaches an argument that raises."""
    text = (RECIPES / f"{topic}.md").read_text(encoding="utf-8")
    prose = re.sub(r"```.*?```", "", text, flags=re.DOTALL)
    shown = re.findall(r"`([^`\n]*=[^`\n]*)`", prose)
    for block in re.findall(r"```python\n(.*?)```", text, re.DOTALL):
        shown += [
            token.string
            for token in tokenize.generate_tokens(io.StringIO(block).readline)
            if token.type == tokenize.COMMENT
        ]
    keywords = set(re.findall(r"(?<![\w.\-])([a-z_]+)=(?!=)", "\n".join(shown)))
    assert keywords - _keywords_tabard_takes() == set()


# the built-in theme's type scale, from its tabard.toml: a size is base x ratio^step (ratio 1.25; page base 10.5, slide
# base 22; display 6 steps, title 4, heading 2, body 0, caption, label and table -1 except a slide's table 0), never
# below body for a heading level
EXPECTED_SIZES = {
    "display": (10.5 * 1.25**6, 22 * 1.25**6),
    "title": (10.5 * 1.25**4, 22 * 1.25**4),
    "heading": (10.5 * 1.25**2, 22 * 1.25**2),
    "body": (10.5, 22),
    "caption": (10.5 / 1.25, 22 / 1.25),
    "table": (10.5 / 1.25, 22),
    "h1": (10.5 * 1.25**2, 22 * 1.25**2),
    "h2": (10.5 * 1.25, 22 * 1.25),
    "h3": (10.5, 22),
    "minimum": (7.5, 14),
}


def test_help_sizes_lists_each_size_in_points_on_a_page_and_a_slide(capsys):
    assert main(["help", "sizes", "--kit", "tabard"]) == 0
    rows = re.findall(r"^\| `(\w+)` \| ([\d.]+) \| ([\d.]+) \|$", capsys.readouterr().out, re.M)
    printed = {(name, medium): float(size) for name, *sizes in rows for medium, size in zip("ps", sizes, strict=True)}
    expected = {
        (name, medium): size for name, sizes in EXPECTED_SIZES.items() for medium, size in zip("ps", sizes, strict=True)
    }
    assert {key: printed[key] for key in expected} == pytest.approx(expected, abs=0.05)


def test_the_brands_guide_shows_the_built_in_themes_sizes_as_help_prints_them(capsys):
    main(["help", "sizes", "--kit", "tabard"])
    rows = [line for line in capsys.readouterr().out.splitlines() if line.startswith("|")]
    guide = (ROOT / "docs" / "guides" / "brands.md").read_text(encoding="utf-8")
    assert "\n".join(rows) in guide


@pytest.mark.parametrize("theme", THEMES)
@pytest.mark.parametrize("kind", KINDS)
def test_an_example_runs_as_printed_with_no_problems(kind, theme, tmp_path, capsys):
    assert main(["example", kind, "--kit", theme]) == 0
    printed = capsys.readouterr().out
    assert str(ROOT) not in printed, "a script that names where tabard is installed runs nowhere else"
    script = tmp_path / f"{kind}.py"
    script.write_text(printed, encoding="utf-8")
    runpy.run_path(str(script), run_name="__main__")
    assert capsys.readouterr().out.strip() == "no problems"
    assert (tmp_path / f"{kind}.pdf").stat().st_size > 0
    assert (tmp_path / f"{kind}-1.png").is_file()


def test_the_two_column_paper_is_the_paper_in_two_columns_with_its_table_across_both(capsys):
    assert main(["example", "paper"]) == 0
    one = capsys.readouterr().out
    assert main(["example", "two-column-paper"]) == 0
    two = capsys.readouterr().out
    assert "columns=2" not in one
    assert "columns=2" in two
    assert "wide=True" in two
    assert "two-column-paper.pdf" in two


@pytest.mark.parametrize("topic", TOPICS)
def test_every_help_topic_has_an_example_or_says_why_not(topic, capsys):
    """`tabard help` and `tabard example` are one list: a topic `help` offers is a kind `example` writes a script for,
    or `example` names why it has none (a topic that is no kind of document)."""
    code = main(["example", topic])
    shown = capsys.readouterr()
    if code == 0:
        assert "import tabard as tb" in shown.out
    else:
        assert f"no example for '{topic}'" in shown.err
        assert f"tabard help {topic}" in shown.err


def test_an_example_without_a_kit_uses_the_kit_tabard_finds(tmp_path, capsys):
    assert main(["example", "badge"]) == 0
    printed = capsys.readouterr().out
    assert "brand=" not in printed
    script = tmp_path / "badge.py"
    script.write_text(printed, encoding="utf-8")
    runpy.run_path(str(script), run_name="__main__")
    assert capsys.readouterr().out.strip() == "no problems"


def test_an_example_writes_no_file(tmp_path):
    main(["example", "card"])
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize(
    ("argv", "named"),
    [
        pytest.param(["example", "banner"], "'banner'", id="an unknown kind names the kinds"),
        pytest.param(["example", "card", "--kit", "hidden"], "'card-front'", id="a kit without the layout names it"),
    ],
)
def test_an_example_the_kit_cannot_make_is_refused(argv, named, light_only_kit, tmp_path, capsys):
    light_only_kit(tmp_path / "hidden", '\n[layout]\nhide = ["card-front"]\n')
    assert main(argv) == 1
    assert named in capsys.readouterr().err
