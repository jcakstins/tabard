# AI agents

tabard comes with an agent skill, `using-tabard`: ask your agent for a report, a deck, a chart, a diagram or a brand
kit, and it writes the script, runs it, checks the problems `save()` reports, looks at the pages and fixes them. One
entry point; the details it reads only when a request needs them (reports, decks, charts, diagrams, brand kits, a kit
made from a company's existing reports and decks, PowerPoint and Word, checks).

It runs the same on Windows, macOS and Linux: the agent needs only [uv](https://docs.astral.sh/uv/), which brings
Python and tabard; with tabard already installed (`tabard --version`) it uses that and needs no uv. Otherwise it installs
tabard from a wheel file the owner gives you (one per system, built by the repository's `Platforms` workflow), never by
name. Copy the skill into your project with any install: `plugin/skills/using-tabard` into `.claude/skills/` (Claude
Code) or `.agents/skills/` (other agents).

## Any agent, in a repository that uses tabard

Paste this into the repository's `CLAUDE.md` or `AGENTS.md`, so an agent there starts from tabard's own help instead of
its source:

```markdown
## Documents: tabard

This repository makes its reports, decks, letters, cards and posters with tabard, in the kit in `kits/acme`. Before
writing a tabard script, run `tabard help` (and `tabard help <kind>`: report, deck, letter, card, postcard, badge,
certificate, poster, office, print); start from `tabard example <kind> --kit kits/acme`; read what `save()` returns;
look at the pages with `tabard preview FILE`; after saving `.html`, run `tabard check FILE.html`. Never set sizes,
positions or colours in a script: the kit decides them.
```

## Claude Code

```text
/plugin install tabard --marketplace jcakstins/tabard
```

(Before Claude Code 2.1.275: `/plugin marketplace add jcakstins/tabard`, then `/plugin install tabard@tabard`.) Then `/tabard:using-tabard make a 6-slide deck about our Q3 results`, or just ask for a deck. Updates are by hand:
`claude plugin marketplace update tabard`, then `claude plugin update tabard@tabard`. To try a local checkout: `claude --plugin-dir plugin`.

## Other agents

The skill is a standard [Agent Skills](https://agentskills.io) folder: `plugin/skills/using-tabard`. Copy it into
`.agents/skills/` in a project, or `~/.agents/skills/` for every project: Codex, Gemini CLI, GitHub Copilot, OpenCode,
Amp and Goose read that folder, by their own documentation. Copilot CLI documents installing it as a plugin from
this repository too: `copilot plugin install jcakstins/tabard:plugin`.
