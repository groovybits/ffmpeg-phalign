//! Find observable sample relations. No scoring, timing inference or map edits.
//! The driver provides same-size planar YUV420 frames with native depth.
use std::collections::HashMap;
use std::{env, fs, io};

fn project(bytes: &[u8], bias: u16) -> Vec<u8> {
    bytes
        .chunks_exact(2)
        .map(|b| {
            let value = u16::from_le_bytes([b[0], b[1]]);
            ((value + bias) >> 2).min(255) as u8
        })
        .collect()
}

// Test one observed quantizer. Restart the 2x2 pattern in each plane.
// Equality is checked over every sample including the two chroma planes.
fn grid(bytes: &[u8], width: usize, height: usize) -> Vec<u8> {
    let mut result = Vec::with_capacity(bytes.len() / 2);
    let mut words = bytes.chunks_exact(2);
    for (w, h) in [
        (width, height),
        (width / 2, height / 2),
        (width / 2, height / 2),
    ] {
        for y in 0..h {
            for x in 0..w {
                let b = words.next().unwrap();
                let value = u16::from_le_bytes([b[0], b[1]]);
                let bias = [[1, 2], [3, 0]][y % 2][x % 2];
                result.push(((value + bias) >> 2).min(255) as u8);
            }
        }
    }
    result
}

fn main() -> io::Result<()> {
    let args: Vec<_> = env::args().skip(1).collect();
    if args.len() != 6 {
        return Err(io::Error::new(
            io::ErrorKind::InvalidInput,
            "use width height a-depth a.raw b-depth b.raw",
        ));
    }
    let width: usize = args[0].parse().unwrap_or(0);
    let height: usize = args[1].parse().unwrap_or(0);
    if width % 2 != 0 || height % 2 != 0 {
        return Err(io::ErrorKind::InvalidInput.into());
    }
    let samples = width
        .checked_mul(height)
        .and_then(|v| v.checked_mul(3))
        .unwrap_or(0)
        / 2;
    if !(1..=64 * 1024 * 1024).contains(&samples) {
        return Err(io::ErrorKind::InvalidInput.into());
    }
    let read = |d: &str, file: &str| -> io::Result<_> {
        let bytes = match d {
            "8" => 1,
            "10" => 2,
            _ => return Err(io::ErrorKind::InvalidInput.into()),
        };
        let length = samples * bytes;
        let size = fs::metadata(file)?.len();
        if size == 0
            || size > 268435456
            || size % (length as u64) != 0
            || size / (length as u64) > 2048
        {
            return Err(io::ErrorKind::InvalidData.into());
        }
        let data = fs::read(file)?;
        if data.len() as u64 != size || (bytes == 2 && data.chunks_exact(2).any(|b| b[1] > 3)) {
            return Err(io::ErrorKind::InvalidData.into());
        }
        Ok((data, length))
    };
    let mut a = read(&args[2], &args[3])?;
    let mut b = read(&args[4], &args[5])?;
    let swapped = a.1 > b.1;
    if swapped {
        std::mem::swap(&mut a, &mut b);
    }
    // Slice keys check full byte equality even when the hashes collide.
    let mut lookup: HashMap<&[u8], Vec<usize>> = HashMap::new();
    for (i, pixels) in a.0.chunks_exact(a.1).enumerate() {
        lookup.entry(pixels).or_default().push(i);
    }
    for (j, pixels) in b.0.chunks_exact(b.1).enumerate() {
        let show = |key: &[u8], kind: &str| {
            if let Some(indices) = lookup.get(key) {
                for i in indices {
                    let (x, y) = if swapped { (j, *i) } else { (*i, j) };
                    println!("{x} {y} {kind}");
                }
            }
        };
        if a.1 == b.1 {
            show(pixels, "identical");
            continue;
        }
        let floor = project(pixels, 0);
        let nearest = project(pixels, 2);
        let tiled = grid(pixels, width, height);
        if floor == nearest {
            let exact_shift = pixels.chunks_exact(2).all(|b| b[0] & 3 == 0);
            show(
                &floor,
                if exact_shift {
                    "shift-compatible"
                } else if floor == tiled {
                    "all-three"
                } else {
                    "both"
                },
            );
        } else {
            show(
                &floor,
                if floor == tiled {
                    "truncated-or-grid"
                } else {
                    "truncated"
                },
            );
            show(
                &nearest,
                if nearest == tiled {
                    "rounded-or-grid"
                } else {
                    "rounded"
                },
            );
        }
        if tiled != floor && tiled != nearest {
            show(&tiled, "grid-2x2");
        }
    }
    Ok(())
}

#[test]
fn depths() {
    let v = [0u16, 1, 2, 3, 4, 1021, 1022, 1023]
        .into_iter()
        .flat_map(u16::to_le_bytes)
        .collect::<Vec<_>>();
    assert_eq!(project(&v, 0), [0, 0, 0, 0, 1, 255, 255, 255]);
    assert_eq!(project(&v, 2), [0, 0, 1, 1, 1, 255, 255, 255]);
}

#[test]
fn grid_restarts_at_plane_edges() {
    let bytes = [2u16; 24]
        .into_iter()
        .flat_map(u16::to_le_bytes)
        .collect::<Vec<_>>();
    let values = grid(&bytes, 4, 4);
    assert_eq!(&values[..8], &[0, 1, 0, 1, 1, 0, 1, 0]);
    assert_eq!(&values[16..], &[0, 1, 1, 0, 0, 1, 1, 0]);
}
