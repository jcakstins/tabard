//! `tabard::gif` through the public API: SVG frames as an animated GIF.

use gif::{ColorOutput, DecodeOptions, Repeat};
use resvg::tiny_skia::Pixmap;
use tabard::{Error, gif, picture};

use crate::common::font;

/// A 96 by 48 px frame (one inch by half an inch at 96 ppi): a white ground, a word in Courier Prime and a square at
/// `x`, so frames differ where the square is.
fn frame(word: &str, x: u32) -> String {
    format!(
        r##"<svg xmlns="http://www.w3.org/2000/svg" width="96" height="48" viewBox="0 0 96 48">
<rect width="96" height="48" fill="#ffffff"/>
<text x="4" y="20" font-family="Courier Prime" font-size="16" fill="#1f2937">{word}</text>
<rect x="{x}" y="30" width="12" height="12" fill="#4f46e5"/></svg>"##
    )
}

fn fonts() -> Vec<std::path::PathBuf> {
    vec![font("courier-prime/CourierPrime-Regular.ttf")]
}

/// One decoded frame: where it goes on the canvas, its size, its delay (hundredths of a second) and its RGBA pixels.
struct Decoded {
    left: u16,
    top: u16,
    width: u16,
    height: u16,
    delay: u16,
    pixels: Vec<u8>,
}

/// The GIF's size, whether it repeats forever, and its frames as stored.
fn decode(bytes: &[u8]) -> ((u16, u16), Repeat, Vec<Decoded>) {
    let mut options = DecodeOptions::new();
    options.set_color_output(ColorOutput::RGBA);
    let mut decoder = options.read_info(bytes).unwrap_or_else(|error| unreachable!("{error}"));
    let size = (decoder.width(), decoder.height());
    let mut frames = Vec::new();
    while let Some(found) = decoder
        .read_next_frame()
        .unwrap_or_else(|error| unreachable!("{error}"))
    {
        frames.push(Decoded {
            left: found.left,
            top: found.top,
            width: found.width,
            height: found.height,
            delay: found.delay,
            pixels: found.buffer.to_vec(),
        });
    }
    (size, decoder.repeat(), frames)
}

/// What a reader sees after each frame: each laid over the ones before, its transparent pixels showing them through
/// (the oracle of `GIF89a`'s "do not dispose").
fn shown(size: (u16, u16), frames: &[Decoded]) -> Vec<Vec<u8>> {
    let (width, _) = (usize::from(size.0), usize::from(size.1));
    let mut canvas = vec![0u8; usize::from(size.0) * usize::from(size.1) * 4];
    let mut seen = Vec::new();
    for frame in frames {
        for row in 0..usize::from(frame.height) {
            for column in 0..usize::from(frame.width) {
                let from = (row * usize::from(frame.width) + column) * 4;
                let pixel = &frame.pixels[from..from + 4];
                if pixel[3] == 0 {
                    continue;
                }
                let to = ((usize::from(frame.top) + row) * width + usize::from(frame.left) + column) * 4;
                canvas[to..to + 4].copy_from_slice(pixel);
            }
        }
        seen.push(canvas.clone());
    }
    seen
}

/// The largest difference in any channel between what a reader sees and the frame's SVG drawn as a PNG by `picture`.
fn largest_difference(seen: &[u8], svg: &str) -> u8 {
    let drawn = picture(svg, &fonts(), 96.0).unwrap_or_else(|error| unreachable!("{error}"));
    let expected = Pixmap::decode_png(&drawn.png).unwrap_or_else(|error| unreachable!("{error}"));
    assert_eq!(expected.data().len(), seen.len());
    expected
        .data()
        .iter()
        .zip(seen)
        .map(|(a, b)| a.abs_diff(*b))
        .max()
        .unwrap_or(0)
}

#[test]
fn each_frame_shows_its_svg_over_the_frames_before() {
    let frames = [frame("Return", 8), frame("Return", 40), frame("Shelve", 72)];
    let bytes = gif(&frames, &[1000, 1000, 1000], &fonts(), 96.0).unwrap_or_else(|error| unreachable!("{error}"));
    let (size, _, decoded) = decode(&bytes);
    assert_eq!(size, (96, 48));
    assert_eq!(decoded.len(), frames.len());
    for (index, (seen, svg)) in shown(size, &decoded).iter().zip(&frames).enumerate() {
        let largest = largest_difference(seen, svg);
        assert!(largest <= 5, "frame {index} differs by {largest} in a channel");
    }
}

#[test]
fn each_frame_is_held_as_long_as_asked_to_the_hundredth_of_a_second() {
    let frames = [frame("A", 8), frame("B", 40), frame("C", 72)];
    let bytes = gif(&frames, &[2000, 500, 1234], &fonts(), 96.0).unwrap_or_else(|error| unreachable!("{error}"));
    let (_, _, decoded) = decode(&bytes);
    let delays: Vec<u16> = decoded.iter().map(|frame| frame.delay).collect();
    assert_eq!(delays, [200, 50, 123]);
}

#[test]
fn it_loops_forever() {
    let bytes = gif(&[frame("A", 8), frame("A", 40)], &[100, 100], &fonts(), 96.0)
        .unwrap_or_else(|error| unreachable!("{error}"));
    let (_, repeat, _) = decode(&bytes);
    assert_eq!(repeat, Repeat::Infinite);
}

#[test]
fn after_the_first_a_frame_holds_only_the_rectangle_that_changed() {
    let bytes = gif(&[frame("Return", 8), frame("Return", 40)], &[100, 100], &fonts(), 96.0)
        .unwrap_or_else(|error| unreachable!("{error}"));
    let (_, _, decoded) = decode(&bytes);
    assert_eq!(
        (decoded[0].left, decoded[0].top, decoded[0].width, decoded[0].height),
        (0, 0, 96, 48)
    );
    // the square moved from x 8 to 40 (12 wide), at y 30 (12 high): only that stretch changed
    let second = &decoded[1];
    assert!(
        second.left >= 7 && second.top >= 29,
        "starts at {}, {}",
        second.left,
        second.top
    );
    assert!(
        second.left + second.width <= 53 && second.top + second.height <= 43,
        "ends at {}, {}",
        second.left + second.width,
        second.top + second.height
    );
}

#[test]
fn a_frame_that_changes_nothing_is_one_clear_pixel_held_as_long() {
    let bytes = gif(&[frame("A", 8), frame("A", 8)], &[100, 700], &fonts(), 96.0)
        .unwrap_or_else(|error| unreachable!("{error}"));
    let (_, _, decoded) = decode(&bytes);
    let second = &decoded[1];
    assert_eq!((second.width, second.height, second.delay), (1, 1, 70));
    assert_eq!(second.pixels[3], 0, "the pixel is not clear");
}

#[test]
fn the_same_frames_give_the_same_bytes() {
    let frames = [frame("Return", 8), frame("Shelve", 72)];
    let first = gif(&frames, &[300, 300], &fonts(), 144.0);
    assert!(first.is_ok(), "{first:?}");
    assert_eq!(first, gif(&frames, &[300, 300], &fonts(), 144.0));
}

#[test]
fn the_gif_is_drawn_at_the_resolution_asked_for() {
    for (ppi, size) in [(96.0, (96, 48)), (144.0, (144, 72))] {
        let bytes = gif(&[frame("A", 8)], &[100], &fonts(), ppi).unwrap_or_else(|error| unreachable!("{error}"));
        assert_eq!(decode(&bytes).0, size, "{ppi} ppi");
    }
}

#[test]
fn what_cannot_be_a_gif_is_refused_saying_why() {
    let one = [frame("A", 8)];
    let taller = frame("A", 8).replace(
        "height=\"48\" viewBox=\"0 0 96 48\"",
        "height=\"60\" viewBox=\"0 0 96 60\"",
    );
    let refusals = [
        (gif(&[], &[], &fonts(), 96.0), "no frames"),
        (gif(&one, &[100, 100], &fonts(), 96.0), "1 frames and 2 delays"),
        (
            gif(&[frame("A", 8), taller], &[100, 100], &fonts(), 96.0),
            "frame 2 is 96 by 60 px",
        ),
        (gif(&one, &[700_000], &fonts(), 96.0), "at most 655350 ms"),
    ];
    for (refused, message) in refusals {
        assert!(
            matches!(&refused, Err(Error::Gif(found)) if found.contains(message)),
            "{message}: {refused:?}"
        );
    }
    for (refused, message) in [
        (gif(&["<svg".to_owned()], &[100], &fonts(), 96.0), "not a drawable SVG"),
        (gif(&one, &[100], &fonts(), 0.0), "ppi must be above 0"),
    ] {
        assert!(
            matches!(&refused, Err(Error::Svg(found)) if found.contains(message)),
            "{message}: {refused:?}"
        );
    }
    let missing = gif(&one, &[100], &[font("missing.ttf")], 96.0);
    assert!(
        matches!(&missing, Err(Error::Font(found)) if found.contains("missing.ttf")),
        "{missing:?}"
    );
}
