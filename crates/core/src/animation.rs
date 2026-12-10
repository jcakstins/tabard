//! An animated GIF of SVG frames (a diagram's scenes): each frame drawn as [`crate::picture`] draws it, then only what
//! changed from the frame before is stored.

use std::path::PathBuf;

use gif::{DisposalMethod, Encoder, Frame, Repeat};

use crate::Error;
use crate::picture::{drawn, options};

/// How hard `NeuQuant` works where a frame holds more than 256 colours (1 the slowest, 30 the fastest): its slowest was
/// 4 to 9 times slower on a diagram's frames and no smaller (docs/design-decisions.md, "GIF").
const SPEED: i32 = 10;
/// The longest a GIF holds a frame, in milliseconds: its delay is a 16-bit count of hundredths of a second (`GIF89a`,
/// "Graphic Control Extension").
const LONGEST_MS: u32 = 655_350;

/// `frames` (SVG documents of one size) as an animated GIF that loops forever: each drawn at `ppi` pixels per inch of
/// its size with the fonts in the files at `fonts` only (as [`crate::picture`]) and held `delays_ms[i]` milliseconds,
/// to the nearest hundredth of a second. The first frame is stored whole; each next one is only the rectangle that
/// changed, its unchanged pixels clear over the frame kept (a frame that changes nothing is one clear pixel).
///
/// Promises: a frame is drawn as its SVG says, with no ground of its own, so a frame that paints its whole area shows
/// as drawn to within its palette (exactly with 256 colours or fewer); the same input gives the same bytes.
///
/// # Errors
///
/// [`Error::Gif`] when there are no frames, not one delay a frame, a delay over 655350 ms, frames of different sizes,
/// or a frame wider or taller than 65535 px; [`Error::Font`] naming the path when a font file cannot be read;
/// [`Error::Svg`] when a frame is not an SVG document or `ppi` is not above 0 and at most [`crate::MAX_PPI`].
pub fn gif(frames: &[String], delays_ms: &[u32], fonts: &[PathBuf], ppi: f64) -> Result<Vec<u8>, Error> {
    if frames.is_empty() {
        return Err(Error::Gif("a GIF needs frames: no frames given".to_owned()));
    }
    if frames.len() != delays_ms.len() {
        return Err(Error::Gif(format!(
            "one delay a frame: {} frames and {} delays",
            frames.len(),
            delays_ms.len()
        )));
    }
    let delays = delays_ms
        .iter()
        .map(|&delay| hundredths(delay))
        .collect::<Result<Vec<u16>, Error>>()?;
    let options = options(fonts)?;
    let mut drawings = Vec::with_capacity(frames.len());
    for (index, svg) in frames.iter().enumerate() {
        let (_, pixmap) = drawn(svg, &options, ppi)?;
        let size = (pixmap.width(), pixmap.height());
        if let Some(&(first, _)) = drawings.first()
            && size != first
        {
            return Err(Error::Gif(format!(
                "frame {} is {} by {} px, not {} by {} as the first",
                index + 1,
                size.0,
                size.1,
                first.0,
                first.1
            )));
        }
        drawings.push((size, pixmap.take())); // premultiplied RGBA: a frame that paints its whole area is opaque
    }
    let ((width, height), _) = drawings[0];
    let mut out = Vec::new();
    let mut encoder = Encoder::new(&mut out, side(width)?, side(height)?, &[]).map_err(|error| failed(&error))?;
    encoder.set_repeat(Repeat::Infinite).map_err(|error| failed(&error))?;
    let mut before: Option<&[u8]> = None;
    for ((_, pixels), delay) in drawings.iter().zip(delays) {
        let mut frame = match before {
            None => Frame::from_rgba_speed(side(width)?, side(height)?, &mut pixels.clone(), SPEED),
            Some(kept) => changed(kept, pixels, width)?,
        };
        frame.delay = delay;
        frame.dispose = DisposalMethod::Keep;
        encoder.write_frame(&frame).map_err(|error| failed(&error))?;
        before = Some(pixels);
    }
    encoder
        .into_inner()
        .map_err(|error| Error::Gif(format!("the GIF cannot be encoded: {error}")))?;
    Ok(out)
}

/// `delay` milliseconds to the nearest hundredth of a second, as a GIF holds a frame.
fn hundredths(delay: u32) -> Result<u16, Error> {
    u16::try_from(delay / 10 + u32::from(delay % 10 >= 5))
        .map_err(|_| Error::Gif(format!("a frame is held at most {LONGEST_MS} ms, not {delay}")))
}

/// A frame's width, height, left or top as a GIF stores it.
fn side(pixels: u32) -> Result<u16, Error> {
    u16::try_from(pixels).map_err(|_| Error::Gif(format!("a GIF is at most 65535 px a side, not {pixels}")))
}

/// The rectangle of `now` (RGBA rows `width` pixels long) that differs from `before`, its unchanged pixels clear; one
/// clear pixel where nothing changed.
fn changed(before: &[u8], now: &[u8], width: u32) -> Result<Frame<'static>, Error> {
    let columns = usize::try_from(width).map_err(|_| Error::Gif(format!("a frame {width} px wide")))?;
    let mut bounds: Option<(usize, usize, usize, usize)> = None; // left, top, right, bottom, each included
    for (at, (old, new)) in before.as_chunks::<4>().0.iter().zip(now.as_chunks::<4>().0).enumerate() {
        if old != new {
            let (x, y) = (at % columns, at / columns);
            bounds = Some(bounds.map_or((x, y, x, y), |(l, t, r, b)| (l.min(x), t.min(y), r.max(x), b.max(y))));
        }
    }
    let Some((left, top, right, bottom)) = bounds else {
        return Ok(Frame::from_rgba_speed(1, 1, &mut [0, 0, 0, 0], SPEED));
    };
    let mut pixels = Vec::with_capacity((right - left + 1) * (bottom - top + 1) * 4);
    for row in top..=bottom {
        for column in left..=right {
            let at = (row * columns + column) * 4;
            let (old, new) = (&before[at..at + 4], &now[at..at + 4]);
            pixels.extend_from_slice(if old == new { &[0, 0, 0, 0] } else { new });
        }
    }
    // every length is within the first frame, which `side` let through
    let short = |value: usize| u16::try_from(value).map_err(|_| Error::Gif(format!("{value} px is too long")));
    let mut frame = Frame::from_rgba_speed(short(right - left + 1)?, short(bottom - top + 1)?, &mut pixels, SPEED);
    frame.left = short(left)?;
    frame.top = short(top)?;
    Ok(frame)
}

fn failed(error: &gif::EncodingError) -> Error {
    Error::Gif(format!("the GIF cannot be encoded: {error}"))
}
