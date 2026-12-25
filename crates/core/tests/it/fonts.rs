//! `tabard::font_info` and `tabard::uncovered` through the public API: the facts of the test fonts, as their makers publish them.

use std::path::{Path, PathBuf};

use tabard::{Error, FontInfo, font_characters, font_info, installed, uncovered, web_font};

use crate::common::font;

/// Courier Prime (static, Regular and Italic), Lexend (one variable file, weights 100 to 900, default 400) and Figtree
/// (variable, 300 to 900, default 300); the defaults as `ttx -t fvar` (fontTools) reads them, the legacy families and
/// bold flags as fontTools reads name ID 1 (Windows, English) and the `OS/2` `fsSelection` bold bit, the ascender,
/// descender and units per em as `ttx -t hhea -t head` reads them.
#[test]
fn a_font_file_gives_its_family_weights_style_and_axes() {
    let rows = [
        (
            "courier-prime/CourierPrime-Regular.ttf",
            "Courier Prime",
            vec![400],
            400,
            false,
            vec![],
            "Courier Prime",
            (1600, -700, 2048),
        ),
        (
            "courier-prime/CourierPrime-Italic.ttf",
            "Courier Prime",
            vec![400],
            400,
            true,
            vec![],
            "Courier Prime",
            (1600, -700, 2048),
        ),
        (
            "lexend/Lexend-wght.ttf",
            "Lexend",
            vec![100, 200, 300, 400, 500, 600, 700, 800, 900],
            400,
            false,
            vec!["wght".to_owned()],
            "Lexend",
            (1000, -250, 1000),
        ),
        (
            "figtree/Figtree[wght].ttf",
            "Figtree",
            vec![300, 400, 500, 600, 700, 800, 900],
            300,
            false,
            vec!["wght".to_owned()],
            "Figtree Light",
            (950, -250, 1000),
        ),
    ];
    for (name, family, weights, default_weight, italic, axes, legacy_family, (ascender, descender, units_per_em)) in
        rows
    {
        let expected = FontInfo {
            family: family.to_owned(),
            weights,
            default_weight,
            italic,
            axes,
            legacy_family: legacy_family.to_owned(),
            bold: false,
            math: false,
            ascender,
            descender,
            units_per_em,
        };
        assert_eq!(font_info(&font(name)), Ok(expected), "{name}");
    }
}

/// Equations are drawn from the OpenType MATH table: a font says whether it has one.
#[test]
fn a_font_says_whether_it_has_a_math_table() {
    let has = |name: &str| {
        font_info(&font(name))
            .unwrap_or_else(|error| unreachable!("{error}"))
            .math
    };
    assert!(has("stix/STIXTwoMath-Regular.otf"));
    assert!(!has("courier-prime/CourierPrime-Regular.ttf"));
}

/// The built-in theme's static Figtree faces: a weight beyond regular and bold has a legacy family of its own, and the
/// bold is its family's bold; as fontTools reads name ID 1 and the `fsSelection` bold bit.
#[test]
fn a_static_weight_gives_the_legacy_family_office_selects_it_by() {
    let rows = [
        ("Figtree-Regular.ttf", "Figtree", false),
        ("Figtree-SemiBold.ttf", "Figtree SemiBold", false),
        ("Figtree-Bold.ttf", "Figtree", true),
        ("IBMPlexMono-Bold.ttf", "IBM Plex Mono", true),
    ];
    for (name, legacy_family, bold) in rows {
        let info = font_info(&font(&format!("../../src/tabard/kits/tabard/fonts/{name}")));
        let found = info.map(|info| (info.family, info.legacy_family, info.bold));
        let family = if name.starts_with("IBM") {
            "IBM Plex Mono"
        } else {
            "Figtree"
        };
        assert_eq!(found, Ok((family.to_owned(), legacy_family.to_owned(), bold)), "{name}");
    }
}

#[test]
fn a_file_that_is_not_a_font_is_refused_naming_it() {
    for name in ["missing.ttf", "courier-prime/OFL.txt"] {
        let refused = font_info(&font(name));
        assert!(
            matches!(&refused, Err(Error::Font(message)) if message.contains(name)),
            "{name}: {refused:?}"
        );
    }
    assert!(matches!(font_info(Path::new("")), Err(Error::Font(_))));
}

/// Lexend and Courier Prime are Latin fonts: neither draws Japanese (their character sets, as their makers publish
/// them); spaces and line breaks are never counted.
#[test]
fn the_characters_no_font_draws_are_named_each_once() {
    let fonts = [
        font("lexend/Lexend-wght.ttf"),
        font("courier-prime/CourierPrime-Regular.ttf"),
    ];
    let texts = ["Birds fly in 群れ.", "群れ, 群れ\n", "Plain Latin", ""].map(str::to_owned);
    assert_eq!(
        uncovered(&texts, &fonts),
        Ok(vec!["群れ".to_owned(), "群れ".to_owned(), String::new(), String::new()])
    );
    assert!(matches!(uncovered(&texts, &[font("missing.ttf")]), Err(Error::Font(_))));
}

/// The test fonts' folder stands in for the system's: Courier Prime is two files there, Lexend one; a family is
/// matched without regard to case, and one no file holds finds nothing.
#[test]
fn a_familys_installed_files_are_found_by_its_name() {
    let folders = [font("")];
    assert_eq!(
        installed("Courier Prime", &folders),
        vec![
            font("courier-prime/CourierPrime-Italic.ttf"),
            font("courier-prime/CourierPrime-Regular.ttf")
        ]
    );
    assert_eq!(installed("lexend", &folders), vec![font("lexend/Lexend-wght.ttf")]);
    assert_eq!(installed("No Such Family", &folders), Vec::<PathBuf>::new());
}

/// A WOFF2 file's table tags, read as the W3C WOFF2 recommendation lays out its header (48 bytes) and table directory
/// (a flags byte whose low 6 bits index the known tags, 63 for a tag that follows; `UIntBase128` lengths), with no
/// code of the core.
fn woff2_tables(data: &[u8]) -> Vec<String> {
    const KNOWN: [&str; 63] = [
        "cmap", "head", "hhea", "hmtx", "maxp", "name", "OS/2", "post", "cvt ", "fpgm", "glyf", "loca", "prep", "CFF ",
        "VORG", "EBDT", "EBLC", "gasp", "hdmx", "kern", "LTSH", "PCLT", "VDMX", "vhea", "vmtx", "BASE", "GDEF", "GPOS",
        "GSUB", "EBSC", "JSTF", "MATH", "CBDT", "CBLC", "COLR", "CPAL", "SVG ", "sbix", "acnt", "avar", "bdat", "bloc",
        "bsln", "cvar", "fdsc", "feat", "fmtx", "fvar", "gvar", "hsty", "just", "lcar", "mort", "morx", "opbd", "prop",
        "trak", "Zapf", "Silf", "Glat", "Gloc", "Feat", "Sill",
    ];
    let base128 = |at: &mut usize| {
        let mut value = 0_u32;
        loop {
            let byte = data[*at];
            *at += 1;
            value = (value << 7) | u32::from(byte & 0x7f);
            if byte & 0x80 == 0 {
                return value;
            }
        }
    };
    assert_eq!(&data[..4], b"wOF2");
    let count = usize::from(u16::from_be_bytes([data[12], data[13]]));
    let mut at = 48;
    let mut tags = Vec::new();
    for _ in 0..count {
        let flags = data[at];
        at += 1;
        let tag = if flags & 0x3f == 63 {
            at += 4;
            String::from_utf8_lossy(&data[at - 4..at]).into_owned()
        } else {
            KNOWN[usize::from(flags & 0x3f)].to_owned()
        };
        base128(&mut at);
        // glyf and loca are transformed at version 0, every other table at any other: then a transform length follows
        if matches!(tag.as_str(), "glyf" | "loca") == (flags >> 6 == 0) {
            base128(&mut at);
        }
        tags.push(tag);
    }
    tags
}

/// A face subset for a web page draws exactly the characters of the text its source draws (Typst's coverage,
/// `uncovered`, is the oracle), as WOFF2, the same bytes each time; a variable font keeps its axes, and every font its
/// cmap and `OS/2`, which a browser needs.
#[test]
fn a_web_font_draws_the_texts_characters_its_source_draws() {
    let text = "Hé, fi → 群 Ω";
    for name in [
        "courier-prime/CourierPrime-Regular.ttf",
        "figtree/Figtree[wght].ttf",
        "lexend/Lexend-wght.ttf",
    ] {
        let path = font(name);
        let subset = web_font(&path, text).unwrap_or_else(|error| unreachable!("{name}: {error}"));
        let missing =
            uncovered(&[text.to_owned()], std::slice::from_ref(&path)).unwrap_or_else(|error| unreachable!("{error}"));
        let mut expected: Vec<char> = text
            .chars()
            .filter(|c| !c.is_whitespace() && !missing[0].contains(*c))
            .collect();
        expected.sort_unstable();
        expected.dedup();
        let drawn = font_characters(&subset).unwrap_or_else(|error| unreachable!("{name}: {error}"));
        let mut drawn_text: Vec<char> = drawn
            .chars()
            .filter(|c| !c.is_whitespace() && text.contains(*c))
            .collect();
        drawn_text.sort_unstable();
        assert_eq!(drawn_text, expected, "{name}");
        assert!(drawn.chars().count() < 40, "{name}: {drawn}");
        assert_eq!(
            web_font(&path, text).as_ref(),
            Ok(&subset),
            "{name}: the same bytes twice"
        );
        let tables = woff2_tables(&subset);
        assert!(
            tables.contains(&"cmap".to_owned()) && tables.contains(&"OS/2".to_owned()),
            "{name}: {tables:?}"
        );
        if name.contains("wght") {
            assert!(
                tables.contains(&"fvar".to_owned()) && tables.contains(&"gvar".to_owned()),
                "{name}: {tables:?}"
            );
        }
    }
}

/// The characters a font maps are read from an OpenType file and from a WOFF2 one alike; a file that is neither is
/// refused.
#[test]
fn a_fonts_characters_are_read_from_its_cmap() {
    let path = font("courier-prime/CourierPrime-Regular.ttf");
    let whole = font_characters(&std::fs::read(&path).unwrap_or_else(|error| unreachable!("{error}")))
        .unwrap_or_else(|error| unreachable!("{error}"));
    assert!(whole.contains('A') && whole.contains('é') && !whole.contains('群'));
    for bad in [&b"not a font"[..], b"wOF2 truncated", b""] {
        assert!(matches!(font_characters(bad), Err(Error::Font(_))), "{bad:?}");
    }
    assert!(matches!(web_font(&font("missing.ttf"), "a"), Err(Error::Font(_))));
}

/// A font with one table, `cmap`, holding one format 12 subtable of one group (`first` to `last`, glyphs from 1).
fn font_with_one_cmap_group(first: u32, last: u32) -> Vec<u8> {
    let mut cmap = Vec::new();
    cmap.extend([0_u16, 1, 3, 10].iter().flat_map(|n| n.to_be_bytes())); // version, one record: Windows, full Unicode
    cmap.extend(12_u32.to_be_bytes()); // the subtable starts after the header and the record
    cmap.extend([12_u16, 0].iter().flat_map(|n| n.to_be_bytes())); // format 12, reserved
    cmap.extend(28_u32.to_be_bytes()); // length
    cmap.extend(0_u32.to_be_bytes()); // language
    cmap.extend(1_u32.to_be_bytes()); // one group
    cmap.extend([first, last, 1].iter().flat_map(|n| n.to_be_bytes()));
    let mut font = Vec::new();
    font.extend(0x0001_0000_u32.to_be_bytes()); // sfnt version
    font.extend([1_u16, 16, 0, 0].iter().flat_map(|n| n.to_be_bytes())); // one table (the rest of the search fields)
    font.extend(*b"cmap");
    font.extend(0_u32.to_be_bytes()); // checksum, unread
    font.extend(28_u32.to_be_bytes()); // offset: after the table record
    font.extend(u32::try_from(cmap.len()).unwrap_or_default().to_be_bytes());
    font.extend(cmap);
    font
}

/// A format 12 cmap group may name 4 billion code points: ttf-parser calls back for each (found by fuzzing: a 90 KB font
/// took over half a minute). Unicode ends at U+10FFFF, so the characters of a font are those up to it.
#[test]
fn a_cmap_group_past_unicode_does_not_make_reading_the_characters_run_for_minutes() {
    let characters =
        font_characters(&font_with_one_cmap_group(0x20, u32::MAX)).unwrap_or_else(|error| unreachable!("{error}"));
    assert!(characters.contains('A'), "{}", characters.len());
    assert!(characters.chars().all(|c| u32::from(c) >= 0x20));
}

/// The subsetter (skera) panics on a font that lacks a table it needs (found by fuzzing: twelve bytes of header): the
/// font is refused as one that cannot be cut down, naming the file, not a panic.
#[test]
fn a_font_the_subsetter_cannot_read_is_refused_not_a_panic() {
    let folder = std::env::temp_dir().join(format!("tabard-font-{}", std::process::id()));
    std::fs::create_dir_all(&folder).unwrap_or_else(|error| unreachable!("{error}"));
    let path = folder.join("headless.ttf");
    std::fs::write(&path, [0, 1, 0, 0, 255, 255, 24, 255, 255, 255, 255, 255])
        .unwrap_or_else(|error| unreachable!("{error}"));
    let result = web_font(&path, "a");
    std::fs::remove_dir_all(&folder).unwrap_or_else(|error| unreachable!("{error}"));
    assert!(
        matches!(&result, Err(Error::Font(message)) if message.contains("headless.ttf")),
        "{result:?}"
    );
}

/// A format 12 cmap group may name four billion code points, and Typst reads every one (found by fuzzing: a mutated
/// 47 KB font filled the memory of the machine). The OpenType specification keeps groups ascending, apart and within
/// Unicode; a font that breaks it is refused, naming the file.
#[test]
fn a_font_whose_cmap_groups_pass_unicode_or_overlap_is_refused_before_it_is_read() {
    let original = std::fs::read(font("stix/STIXTwoMath-Regular.otf")).unwrap_or_else(|error| unreachable!("{error}"));
    let tables = usize::from(u16::from_be_bytes([original[4], original[5]]));
    let record = (0..tables)
        .map(|index| 12 + 16 * index)
        .find(|at| &original[*at..*at + 4] == b"cmap")
        .unwrap_or_else(|| unreachable!("a cmap table"));
    let cmap = usize::try_from(u32::from_be_bytes([
        original[record + 8],
        original[record + 9],
        original[record + 10],
        original[record + 11],
    ]))
    .unwrap_or_else(|error| unreachable!("{error}"));
    let records = usize::from(u16::from_be_bytes([original[cmap + 2], original[cmap + 3]]));
    let subtable = (0..records)
        .map(|index| {
            let at = cmap + 4 + 8 * index + 4;
            cmap + usize::try_from(u32::from_be_bytes([
                original[at],
                original[at + 1],
                original[at + 2],
                original[at + 3],
            ]))
            .unwrap_or_else(|error| unreachable!("{error}"))
        })
        .find(|at| original[*at..*at + 2] == [0, 12])
        .unwrap_or_else(|| unreachable!("a format 12 subtable"));
    let first_group = subtable + 16;
    let folder = std::env::temp_dir().join(format!("tabard-cmap-{}", std::process::id()));
    std::fs::create_dir_all(&folder).unwrap_or_else(|error| unreachable!("{error}"));
    for (what, edit) in [
        ("a group past Unicode", (first_group + 4, 0xFFFF_FFFF_u32)),
        ("a group that ends before it starts", (first_group + 4, 0)),
        ("a second group inside the first", (first_group + 12, 0)),
    ] {
        let mut broken = original.clone();
        broken[edit.0..edit.0 + 4].copy_from_slice(&edit.1.to_be_bytes());
        let path = folder.join("broken.ttf");
        std::fs::write(&path, &broken).unwrap_or_else(|error| unreachable!("{error}"));
        let result = font_info(&path).map(|info| info.family);
        assert!(
            matches!(&result, Err(Error::Font(message)) if message.contains("cmap")),
            "{what}: {result:?}"
        );
    }
    std::fs::remove_dir_all(&folder).unwrap_or_else(|error| unreachable!("{error}"));
}

/// A condensed cut keeps the width word in its family: Typst trims it (`Courier Prime Condensed` is `Courier Prime`),
/// which made the cut and the regular width of the design one family a document could not tell apart. The condensed
/// file is Courier Prime Regular with its advances at 80 % and its width class (`OS/2`) set to condensed, as fontTools
/// writes it; the family is what its name table says.
#[test]
fn a_condensed_cut_is_a_family_of_its_own() {
    let family = |name: &str| font_info(&font(name)).map(|info| info.family);
    assert_eq!(
        family("courier-prime/CourierPrime-Regular.ttf"),
        Ok("Courier Prime".to_owned())
    );
    assert_eq!(
        family("courier-prime/CourierPrimeCondensed-Regular.ttf"),
        Ok("Courier Prime Condensed".to_owned())
    );
}
