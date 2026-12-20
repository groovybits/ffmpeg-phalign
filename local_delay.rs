//! Diagnostic only. Predict a signed shift in a moving region from two triplets,
//! then test it on three disjoint triplets. No change to the matcher or its maps.
use std::io::{self, Read, Write};

const SIDE: usize = 32;
const SAMPLES: usize = 3 * SIDE * SIDE;
const FRAMES: usize = 15;
type Frame = [u8; SAMPLES];

#[derive(Clone, Copy, Default)]
struct Evidence {
    motion: f64,
    cross: f64,
    error: f64,
}

impl Evidence {
    fn add(&mut self, speed: f64, residual: f64) {
        self.motion += speed * speed;
        self.cross += speed * residual;
        self.error += residual * residual;
    }

    // Reduction in squared residual energy compared with zero displacement.
    fn gain(self, shift: f64) -> f64 {
        shift * (2.0 * self.cross - shift * self.motion) / self.error.max(1.0)
    }
}

fn region(frame: &Frame, tile: usize, plane: usize) -> [f64; 64] {
    let start = plane * SIDE * SIDE + tile / 4 * 8 * SIDE + tile % 4 * 8;
    let samples: [f64; 64] =
        std::array::from_fn(|n| f64::from(frame[start + n / 8 * SIDE + n % 8]));
    let mean = samples.iter().sum::<f64>() / 64.0;
    samples.map(|s| s - mean)
}

fn observe(a: &[Frame], b: &[Frame], tile: usize, centers: &[usize], planes: &[usize]) -> Evidence {
    let mut evidence = Evidence::default();
    for &center in centers {
        for &plane in planes {
            let extract = |frames: &[Frame]| {
                [center - 1, center, center + 1].map(|i| region(&frames[i], tile, plane))
            };
            let x = extract(a);
            let y = extract(b);
            for n in 0..64 {
                let dx = 0.5 * (x[2][n] - x[0][n]);
                let dy = 0.5 * (y[2][n] - y[0][n]);
                let floor = if plane == 0 { 4.0 } else { 1.0 };
                if dx * dy > 0.0 && dx.abs().min(dy.abs()) >= floor {
                    evidence.add(0.5 * (dx + dy), y[1][n] - x[1][n]);
                }
            }
        }
    }
    evidence
}

fn vote(a: &[Frame], b: &[Frame]) -> Option<(usize, f64)> {
    if a.len() != FRAMES || b.len() != FRAMES {
        return None;
    }
    let mut best = None;
    let mut score = 0.0;
    for tile in 0..16 {
        let fit = observe(a, b, tile, &[4, 10], &[0]);
        if fit.motion < 1024.0 {
            continue;
        }
        let shift = fit.cross / fit.motion;
        let explained = fit.cross * shift / fit.error.max(1.0);
        if (0.025..=0.80).contains(&shift.abs()) && explained >= 0.10 && explained > score {
            best = Some((tile, shift));
            score = explained;
        }
    }
    // Pick one region before inspecting the test data. Never retry another.
    let (tile, shift) = best?;
    if observe(a, b, tile, &[7], &[0]).gain(shift) >= 0.05
        && observe(a, b, tile, &[1, 13], &[0]).gain(shift) >= 0.05
        && observe(a, b, tile, &[1, 7, 13], &[1, 2]).gain(shift) >= 0.02
    {
        best
    } else {
        None
    }
}

// Pipe pairs of 15 consecutive 32x32 Y, Cb, Cr thumbnails. The caller owns
// the map. Output the tile and shift estimate, or a dash for no evidence.
fn run(mut input: impl Read, mut output: impl Write) -> io::Result<()> {
    let mut frames = [[0u8; SAMPLES]; FRAMES * 2];
    loop {
        if input.read(&mut frames[0][..1])? == 0 {
            return Ok(());
        }
        input.read_exact(&mut frames[0][1..])?;
        for plane in &mut frames[1..] {
            input.read_exact(plane)?;
        }
        let (a, b) = frames.split_at(FRAMES);
        match vote(a, b) {
            Some((tile, shift)) => writeln!(output, "{tile} {shift}")?,
            None => writeln!(output, "-")?,
        }
    }
}

fn main() -> io::Result<()> {
    run(io::stdin().lock(), io::stdout().lock())
}

#[cfg(test)]
mod tests {
    use super::*;

    fn sweep(step: i32) -> Vec<Frame> {
        (0..15)
            .map(|k| {
                let mut f = [128u8; SAMPLES];
                for plane in 0..3 {
                    for x in 0..8 {
                        for y in 0..8 {
                            let sign = if x % 2 == 0 { 1 } else { -1 };
                            f[plane * 1024 + y * 32 + x] =
                                (128 + sign * (8 * (k - 7) + step)) as u8;
                        }
                    }
                }
                f
            })
            .collect()
    }

    #[test]
    fn symmetric_shift_and_clean_control() {
        let a = sweep(0);
        let b = sweep(2);
        assert_eq!(vote(&a, &b), Some((0, 0.25)));
        assert_eq!(vote(&b, &a), Some((0, -0.25)));
        assert_eq!(vote(&a, &a), None);
        assert_eq!(vote(&a[..14], &b), None);
    }

    #[test]
    fn prediction_needs_independent_support() {
        let a = sweep(0);
        for (frames, start, end) in [
            (&[7][..], 0, 1024),
            (&[1, 13][..], 0, 1024),
            (&[1, 7, 13][..], 1024, 3072),
        ] {
            let mut b = sweep(2);
            for &t in frames {
                b[t][start..end].copy_from_slice(&a[t][start..end]);
            }
            assert_eq!(vote(&a, &b), None);
        }
    }

    #[test]
    fn short_reads_fail_closed() {
        assert_eq!(
            run(&[0u8; 3][..], Vec::new()).unwrap_err().kind(),
            io::ErrorKind::UnexpectedEof
        );
    }
}
