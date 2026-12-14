//! The LaTeX a BibTeX field holds, read as text: `M$_{23}$C$_6$`, `No.\ 43`, `Fe\textsubscript{3}C`, `\&`, `~`, and TeX's double quotes (two
//! backticks, then two apostrophes).
//!
//! A bibliography file is LaTeX by definition, so its common commands and `$..$` sub- and superscripts are set, not
//! printed. Nothing is evaluated: a command this does not know is dropped and its argument kept.

use crate::citations::{Piece, Script};

/// The text of `piece` with its LaTeX read, as pieces set like `piece` (and raised or lowered where LaTeX does);
/// `math` for the inside of `$..$`.
pub(crate) fn read(piece: &Piece, math: bool) -> Vec<Piece> {
    let letters: Vec<char> = piece.text.chars().collect();
    let mut out = Vec::new();
    let mut at = 0;
    run(&letters, &mut at, piece, math, &mut out);
    out
}

fn run(letters: &[char], at: &mut usize, base: &Piece, math: bool, out: &mut Vec<Piece>) {
    let mut text = String::new();
    let flush = |text: &mut String, out: &mut Vec<Piece>| {
        if !text.is_empty() {
            out.push(Piece {
                text: std::mem::take(text),
                ..base.clone()
            });
        }
    };
    while let Some(&letter) = letters.get(*at) {
        *at += 1;
        match letter {
            '\\' => command(letters, at, base, &mut text, out),
            '~' if !math => text.push('\u{a0}'),
            // TeX's double quotes; in maths `''` is a prime
            '`' | '\'' if !math && letters.get(*at) == Some(&letter) => {
                *at += 1;
                text.push(if letter == '`' { '\u{201c}' } else { '\u{201d}' });
            }
            '{' | '}' => {}
            '_' | '^' if math => {
                flush(&mut text, out);
                let script = if letter == '_' { Script::Sub } else { Script::Super };
                let inner = argument(letters, at);
                out.extend(read(
                    &Piece {
                        text: inner,
                        script,
                        ..base.clone()
                    },
                    true,
                ));
            }
            _ => text.push(letter),
        }
    }
    flush(&mut text, out);
}

/// A backslash was read: a control symbol (`\ `, `\&`), or a command and its braced argument.
fn command(letters: &[char], at: &mut usize, base: &Piece, text: &mut String, out: &mut Vec<Piece>) {
    let Some(&first) = letters.get(*at) else { return };
    if !first.is_ascii_alphabetic() {
        *at += 1;
        match first {
            ' ' => text.push(' '),
            ',' | ';' | ':' => text.push('\u{2009}'),
            '-' => {}
            other => text.push(other), // \& \% \$ \_ \# \{ \}
        }
        return;
    }
    let start = *at;
    while letters.get(*at).is_some_and(char::is_ascii_alphabetic) {
        *at += 1;
    }
    let name: String = letters[start..*at].iter().collect();
    // a space ends a command name and is not text
    if letters.get(*at) == Some(&' ') && !matches!(name.as_str(), "emph" | "textit") {
        *at += 1;
    }
    if let Some(symbol) = symbol(&name) {
        text.push(symbol);
        return;
    }
    let styled = |piece: Piece| -> Piece { piece };
    let mut set = |change: &dyn Fn(&mut Piece)| {
        if !text.is_empty() {
            out.push(Piece {
                text: std::mem::take(text),
                ..base.clone()
            });
        }
        let inner = argument(letters, at);
        let mut piece = styled(base.clone());
        change(&mut piece);
        piece.text = inner;
        out.extend(read(&piece, true));
    };
    match name.as_str() {
        "emph" | "textit" | "textsl" | "mathit" => set(&|piece| piece.emphasis = true),
        "textbf" | "mathbf" => set(&|piece| piece.strong = true),
        "textsc" => set(&|piece| piece.small_caps = true),
        "textsuperscript" => set(&|piece| piece.script = Script::Super),
        "textsubscript" => set(&|piece| piece.script = Script::Sub),
        // `\mathrm{..}`, `\text{..}`, `\textrm{..}` and any command not known: its argument is kept as it is
        _ => {}
    }
}

/// The braced group at `at`, without its braces, or the one letter there.
fn argument(letters: &[char], at: &mut usize) -> String {
    let Some(&first) = letters.get(*at) else {
        return String::new();
    };
    *at += 1;
    if first != '{' {
        return if first == '\\' {
            format!("\\{}", take_command(letters, at))
        } else {
            first.to_string()
        };
    }
    let mut depth = 1;
    let mut inner = String::new();
    while let Some(&letter) = letters.get(*at) {
        *at += 1;
        match letter {
            '{' => depth += 1,
            '}' => {
                depth -= 1;
                if depth == 0 {
                    break;
                }
            }
            _ => {}
        }
        inner.push(letter);
    }
    inner
}

fn take_command(letters: &[char], at: &mut usize) -> String {
    let start = *at;
    while letters.get(*at).is_some_and(char::is_ascii_alphabetic) {
        *at += 1;
    }
    letters[start..*at].iter().collect()
}

/// Whether `name` is a LaTeX symbol command this reads (`alpha`, `times`).
pub(crate) fn is_symbol(name: &str) -> bool {
    symbol(name).is_some()
}

/// The character a LaTeX symbol command stands for.
fn symbol(name: &str) -> Option<char> {
    const GREEK: &str = "alpha:α beta:β gamma:γ delta:δ epsilon:ε varepsilon:ε zeta:ζ eta:η theta:θ iota:ι kappa:κ \
        lambda:λ mu:μ nu:ν xi:ξ pi:π rho:ρ sigma:σ tau:τ upsilon:υ phi:φ chi:χ psi:ψ omega:ω Gamma:Γ Delta:Δ Theta:Θ \
        Lambda:Λ Xi:Ξ Pi:Π Sigma:Σ Phi:Φ Psi:Ψ Omega:Ω times:× pm:± cdot:· circ:° degree:° deg:° approx:≈ leq:≤ geq:≥ \
        neq:≠ infty:∞ rightarrow:→ to:→ ldots:… textendash:– textemdash:— ss:ß";
    GREEK.split_whitespace().find_map(|pair| {
        pair.split_once(':')
            .filter(|(word, _)| *word == name)
            .and_then(|(_, symbol)| symbol.chars().next())
    })
}
