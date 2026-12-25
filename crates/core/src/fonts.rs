//! Font files: read for Typst, which sees no other fonts, and the facts a brand check needs.

use std::fs;
use std::path::{Path, PathBuf};

use read_fonts::FontRef;
use read_fonts::collections::IntSet;
use read_fonts::types::{NameId, Tag as SkeraTag};
use skera::{Plan, SubsetFlags};
use typst::foundations::Bytes;
use typst::text::{Font, FontStyle, Tag};
use usvg::fontdb;

use crate::Error;
use crate::error::guarded;

/// What a font file holds, as Typst reads it.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct FontInfo {
    /// The family Typst selects the font by (`text(font: ..)`).
    pub family: String,
    /// The weights the file draws: its one weight, or for a variable font each hundred (100 to 900) its `wght` axis
    /// reaches.
    pub weights: Vec<u16>,
    /// The weight drawn when none is asked for: its one weight, or a variable font's default instance on its `wght`
    /// axis (in `fvar`), which Typst also draws for text in an SVG image set at the regular weight.
    pub default_weight: u16,
    /// Whether the face is italic or oblique.
    pub italic: bool,
    /// The tags of its variation axes (`wght`, `opsz`, ...); empty for a static font.
    pub axes: Vec<String>,
    /// The family Office selects the face by: its legacy family name (name ID 1, in English where the file names it
    /// in several languages), which names a weight beyond regular and bold apart (`Figtree SemiBold`); the family
    /// when the file gives none.
    pub legacy_family: String,
    /// Whether the face is the bold of its legacy family (the `OS/2` bold flag), which Office selects with its bold
    /// switch.
    pub bold: bool,
    /// How far a line reaches above its baseline, in font units: the `hhea` ascender, the top of the box a browser
    /// gives a line of text.
    pub ascender: i16,
    /// How far below: the `hhea` descender, negative below the baseline.
    pub descender: i16,
    /// The font units in an em (`head`).
    pub units_per_em: u16,
    /// Whether the face has an OpenType `MATH` table, which Typst needs to set equations in it.
    pub math: bool,
}

/// The facts of the font file at `path`; a collection (`.ttc`) is described by its first face.
///
/// # Errors
///
/// [`Error::Font`] naming the path when the file cannot be read or holds no font.
pub fn font_info(path: &Path) -> Result<FontInfo, Error> {
    let font = faces(path)?.into_iter().next().ok_or_else(|| not_a_font(path))?;
    let info = &book_info(&font);
    let (weights, default_weight) = match info.axes.iter().find(|axis| axis.tag == Tag::from_bytes(b"wght")) {
        Some(axis) => (
            (100..=900)
                .step_by(100)
                .filter(|&weight| (axis.min.0..=axis.max.0).contains(&f32::from(weight)))
                .collect(),
            weight_number(axis.default.0),
        ),
        None => (vec![info.variant.weight.to_number()], info.variant.weight.to_number()),
    };
    // Typst read the face already, so it parses
    let face = ttf_parser::Face::parse(font.data(), font.index()).map_err(|_| not_a_font(path))?;
    Ok(FontInfo {
        family: info.family.clone(),
        weights,
        default_weight,
        italic: info.variant.style != FontStyle::Normal,
        axes: info.axes.iter().map(|axis| axis.tag.to_string()).collect(),
        legacy_family: legacy_family(&face).unwrap_or_else(|| info.family.clone()),
        bold: face.is_bold(),
        ascender: face.tables().hhea.ascender,
        descender: face.tables().hhea.descender,
        units_per_em: face.units_per_em(),
        math: face.tables().math.is_some(),
    })
}

/// The characters of each of `texts` that no face in the files at `fonts` draws, each once, in the order they first
/// appear; white space and control characters, which draw nothing, are never counted. Typst falls back to no other
/// font, so such a character shows as an empty box.
///
/// # Errors
///
/// [`Error::Font`] naming the path when a file cannot be read or holds no font.
pub fn uncovered(texts: &[String], fonts: &[PathBuf]) -> Result<Vec<String>, Error> {
    let faces = load(fonts)?;
    Ok(texts
        .iter()
        .map(|text| {
            let mut missing = String::new();
            for c in text.chars() {
                if c.is_whitespace() || c.is_control() || missing.contains(c) {
                    continue;
                }
                if !faces.iter().any(|face| face.info().coverage.contains(u32::from(c))) {
                    missing.push(c);
                }
            }
            missing
        })
        .collect())
}

/// The face in the file at `path` (a collection's first) cut down for a web page: only the glyphs the characters of
/// `text` need, with what its layout tables reach from them (ligatures, alternates), its variation axes kept and its
/// hinting dropped, as WOFF2 (W3C), the same bytes for the same inputs. A character the face does not draw is left
/// out.
///
/// # Errors
///
/// [`Error::Font`] naming the path when the file cannot be read, holds no font, or cannot be cut down or encoded (a
/// font that lacks a table the cutting needs is refused so, not a panic).
pub fn web_font(path: &Path, text: &str) -> Result<Vec<u8>, Error> {
    let refused = |error: &dyn std::fmt::Display| Error::Font(format!("{}: {error}", path.display()));
    let data = fs::read(path).map_err(|error| refused(&error))?;
    // skera panics on a font that lacks a table it needs: such a font cannot be cut down
    guarded("cutting the font down", || cut_down(&data, text, &refused)).map_err(|error| match error {
        Error::Internal(message) => refused(&message),
        other => other,
    })
}

/// `data`, a font file, cut down to the glyphs of `text` and encoded as WOFF2 (see [`web_font`]); `refused` makes the
/// error of a font that cannot be.
fn cut_down(data: &[u8], text: &str, refused: &dyn Fn(&dyn std::fmt::Display) -> Error) -> Result<Vec<u8>, Error> {
    let face = FontRef::from_index(data, 0).map_err(|error| refused(&error))?;
    // HarfBuzz's defaults (hb-subset-input.cc), as skera's own command sets them: the tables no browser reads dropped,
    // the name records of family, style and licence kept, every script, the default layout features
    let dropped: IntSet<SkeraTag> = [
        skera::MORX,
        skera::MORT,
        skera::KERX,
        skera::KERN,
        skera::JSTF,
        skera::DSIG,
        SkeraTag::new(b"EBDT"),
        SkeraTag::new(b"EBLC"),
        skera::EBSC,
        SkeraTag::new(b"SVG "),
        skera::PCLT,
        skera::LTSH,
        SkeraTag::new(b"Feat"),
        skera::GLAT,
        skera::GLOC,
        skera::SILF,
        skera::SILL,
    ]
    .into_iter()
    .collect();
    let mut names = IntSet::<NameId>::empty();
    names.insert_range(NameId::from(0)..=NameId::from(6));
    let mut languages = IntSet::<u16>::empty();
    languages.insert(0x0409); // English (United States), the Windows record every font carries
    let mut scripts = IntSet::<SkeraTag>::empty();
    scripts.invert();
    let plan = Plan::new(
        &IntSet::empty(),
        &text.chars().map(u32::from).collect(),
        &face,
        SubsetFlags::SUBSET_FLAGS_NO_HINTING,
        &dropped,
        &scripts,
        &skera::DEFAULT_LAYOUT_FEATURES.iter().copied().collect(),
        &names,
        &languages,
    );
    let subset = skera::subset_font(&face, &plan).map_err(|error| refused(&error))?;
    ttf2woff2::encode(&subset, ttf2woff2::BrotliQuality::default()).map_err(|error| refused(&error))
}

/// The characters the font `data` (OpenType, or WOFF2 as `web_font` writes it: no table transformed but `glyf` and
/// `loca`) maps to a glyph in its Unicode cmap subtables, each once, in code point order; a collection's first face.
///
/// # Errors
///
/// [`Error::Font`] when `data` is neither or has no cmap.
pub fn font_characters(data: &[u8]) -> Result<String, Error> {
    let refused = || Error::Font("not an OpenType or WOFF2 font with a cmap".to_owned());
    let cmap = if data.starts_with(b"wOF2") {
        woff2_table(data, 0).ok_or_else(refused)? // cmap is the first of WOFF2's known tags
    } else {
        ttf_parser::RawFace::parse(data, 0)
            .ok()
            .and_then(|face| face.table(ttf_parser::Tag::from_bytes(b"cmap")))
            .ok_or_else(refused)?
            .to_vec()
    };
    let table = ttf_parser::cmap::Table::parse(&cmap).ok_or_else(refused)?;
    let mut found = std::collections::BTreeSet::new();
    // not `Subtable::codepoints`: it calls back for every code point of every group, and a group may name 4 billion
    for subtable in table
        .subtables
        .into_iter()
        .filter(ttf_parser::cmap::Subtable::is_unicode)
    {
        found.extend((0..=u32::from(char::MAX)).filter_map(char::from_u32).filter(|point| {
            subtable
                .glyph_index(u32::from(*point))
                .is_some_and(|glyph| glyph.0 != 0)
        }));
    }
    Ok(found.into_iter().collect())
}

/// The table of WOFF2 `data` whose known-tag index (the WOFF2 recommendation, 5.1) is `index`, as stored: its bytes
/// in the decompressed stream (the tables follow one another there, each as long as its transform length when it has
/// one, else its original length).
fn woff2_table(data: &[u8], index: u8) -> Option<Vec<u8>> {
    let count = usize::from(u16::from_be_bytes([*data.get(12)?, *data.get(13)?]));
    let compressed = usize::try_from(u32::from_be_bytes(data.get(20..24)?.try_into().ok()?)).ok()?;
    let mut at = 48; // the header's length
    let base128 = |at: &mut usize| {
        let mut value = 0_usize;
        for _ in 0..5 {
            let byte = *data.get(*at)?;
            *at += 1;
            value = (value << 7) | usize::from(byte & 0x7f);
            if byte & 0x80 == 0 {
                return Some(value);
            }
        }
        None
    };
    let mut place = None;
    let mut offset = 0;
    for _ in 0..count {
        let flags = *data.get(at)?;
        at += 1;
        let known = flags & 0x3f;
        if known == 63 {
            at += 4; // a tag of its own
        }
        let original = base128(&mut at)?;
        let transformed = matches!(known, 10 | 11) == (flags >> 6 == 0); // glyf and loca: version 0 transforms
        let length = if transformed { base128(&mut at)? } else { original };
        if known == index {
            place = Some((offset, length));
        }
        offset += length;
    }
    let (start, length) = place?;
    let mut stream = Vec::new();
    brotli_decompressor::BrotliDecompress(&mut data.get(at..at.checked_add(compressed)?)?, &mut stream).ok()?;
    stream.get(start..start.checked_add(length)?).map(<[u8]>::to_vec)
}

/// The installed font files that hold a face of `family` (matched without regard to ASCII case), sorted, each once:
/// those in `folders` and their subfolders when it names any, else those in the system's font folders (the
/// platform's standard ones; fontconfig's on Linux). Only the files' name tables are read.
#[must_use]
pub fn installed(family: &str, folders: &[PathBuf]) -> Vec<PathBuf> {
    let mut database = fontdb::Database::new();
    if folders.is_empty() {
        database.load_system_fonts();
    }
    for folder in folders {
        database.load_fonts_dir(folder);
    }
    let mut files: Vec<PathBuf> = database
        .faces()
        .filter(|face| face.families.iter().any(|(name, _)| name.eq_ignore_ascii_case(family)))
        .filter_map(|face| match &face.source {
            fontdb::Source::File(path) | fontdb::Source::SharedFile(path, _) => Some(path.clone()),
            fontdb::Source::Binary(_) => None,
        })
        .collect();
    files.sort();
    files.dedup();
    files
}

/// The face's legacy family name (name ID 1): the Windows English (United States) record first, as Office reads it,
/// else the first other record that decodes.
fn legacy_family(face: &ttf_parser::Face<'_>) -> Option<String> {
    name(face, ttf_parser::name_id::FAMILY)
}

/// The face's name record `id`: the Windows English (United States) record first, else the first other that decodes.
fn name(face: &ttf_parser::Face<'_>, id: u16) -> Option<String> {
    let records: Vec<_> = face.names().into_iter().filter(|name| name.name_id == id).collect();
    let english = records.iter().find(|name| {
        name.platform_id == ttf_parser::PlatformId::Windows
            && name.language() == ttf_parser::Language::English_UnitedStates
    });
    english
        .and_then(ttf_parser::name::Name::to_string)
        .or_else(|| records.iter().find_map(ttf_parser::name::Name::to_string))
}

/// A `wght` axis value as a weight number: rounded, within 1 to 1000 (the axis's range in the OpenType `fvar` spec).
#[expect(
    clippy::cast_possible_truncation,
    clippy::cast_sign_loss,
    reason = "clamped to 1..=1000 first, which u16 holds exactly"
)]
fn weight_number(value: f32) -> u16 {
    value.round().clamp(1.0, 1000.0) as u16
}

/// What Typst's font book holds for `font`: its facts, with the family a width keeps. Typst trims a style word from a
/// family (`Barlow Condensed` is `Barlow`), so a condensed cut and the regular width of one design are one family and a
/// document cannot name them apart. A face of another width than normal is set by its typographic family (name ID 16,
/// else the legacy family, name ID 1), which holds the width word.
pub(crate) fn book_info(font: &Font) -> typst::text::FontInfo {
    let mut info = font.info().clone();
    if info.variant.stretch != typst::text::FontStretch::NORMAL
        && let Ok(face) = ttf_parser::Face::parse(font.data(), font.index())
        && let Some(family) = name(&face, ttf_parser::name_id::TYPOGRAPHIC_FAMILY).or_else(|| legacy_family(&face))
    {
        info.family = family;
    }
    info
}

/// Every face in the files at `paths`, in order: the only fonts a document can use.
pub(crate) fn load(paths: &[PathBuf]) -> Result<Vec<Font>, Error> {
    let mut fonts = Vec::new();
    for path in paths {
        fonts.extend(faces(path)?);
    }
    Ok(fonts)
}

/// The faces in the file at `path`: at least one.
fn faces(path: &Path) -> Result<Vec<Font>, Error> {
    let data = fs::read(path).map_err(|error| Error::Font(format!("{}: {error}", path.display())))?;
    for index in 0..ttf_parser::fonts_in_collection(&data).unwrap_or(1) {
        let cmap = ttf_parser::RawFace::parse(&data, index)
            .ok()
            .and_then(|face| face.table(ttf_parser::Tag::from_bytes(b"cmap")));
        if cmap.is_some_and(|table| !groups_are_unicode(table)) {
            return Err(Error::Font(format!(
                "{}: its cmap has a group of code points past U+10FFFF, or out of order",
                path.display()
            )));
        }
    }
    let faces: Vec<Font> = Font::iter(Bytes::new(data)).collect();
    if faces.is_empty() {
        Err(not_a_font(path))
    } else {
        Ok(faces)
    }
}

/// Whether every format 12 and 13 subtable of the `cmap` table lists its groups of code points as the OpenType
/// specification requires: in ascending order, none overlapping, none past U+10FFFF. Typst walks every code point of
/// every group, and a group may name four billion (a 90 KB font filled the memory of the machine, found by fuzzing);
/// a font that keeps the rule has at most one group entry per code point.
fn groups_are_unicode(cmap: &[u8]) -> bool {
    let number = |at: usize, width: usize| {
        cmap.get(at..at + width).map(|bytes| {
            bytes
                .iter()
                .fold(0_usize, |value, byte| (value << 8) | usize::from(*byte))
        })
    };
    let Some(records) = number(2, 2) else { return true };
    (0..records).all(|record| {
        let Some(start) = number(4 + 8 * record + 4, 4) else {
            return true;
        };
        if !matches!(number(start, 2), Some(12 | 13)) {
            return true;
        }
        let Some(count) = number(start + 12, 4) else {
            return true;
        };
        let mut next = 0; // the first code point the next group may start at
        (0..count).all(|group| {
            let at = start + 16 + 12 * group;
            let (Some(first), Some(last)) = (number(at, 4), number(at + 4, 4)) else {
                return true;
            };
            let ordered = first >= next && first <= last && last <= usize::try_from(u32::from(char::MAX)).unwrap_or(0);
            next = last + 1;
            ordered
        })
    })
}

/// The refusal of the file at `path`, which holds no font.
fn not_a_font(path: &Path) -> Error {
    Error::Font(format!("{}: not a font file", path.display()))
}
