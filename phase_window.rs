//! Bounded two-to-one timing probe. This diagnostic emits no picture matches.
//! Read triples of two fast thumbnails and one slow thumbnail. Each thumbnail
//! has a little-endian i64 PTS in microseconds followed by the bridge planes.
use framealign_bridge::{framealign_batch_v1, Pair};
use std::collections::VecDeque;
use std::io::{self, ErrorKind, Read, Write};

const N: usize = 9;
const AREA: usize = 32 * 32 * 3;
const VOTES: usize = 6;
const TOLERANCE: i128 = 2000;

struct Frame {
    pts: i64,
    data: [u8; AREA],
}
type Triple = [Frame; 3];

fn read_frame(input: &mut impl Read) -> io::Result<Frame> {
    let mut pts = [0; 8];
    input.read_exact(&mut pts)?;
    let mut data = [0; AREA];
    input.read_exact(&mut data)?;
    Ok(Frame {
        pts: i64::from_le_bytes(pts),
        data,
    })
}

fn clocks_ok(window: &VecDeque<Triple>) -> bool {
    let first = &window[0];
    for (i, block) in window.iter().enumerate() {
        let [a, b, c] = [block[0].pts, block[1].pts, block[2].pts];
        if a == i64::MIN
            || c == i64::MIN
            || a >= b
            || (i > 0 && (window[i - 1][1].pts >= a || window[i - 1][2].pts >= c))
        {
            return false;
        }
        let elapsed = |k: usize| i128::from(block[k].pts) - i128::from(first[k].pts);
        if (0..2).any(|k| (elapsed(k) - elapsed(2)).abs() > TOLERANCE) {
            return false;
        }
    }
    true
}

fn support(window: &VecDeque<Triple>, phase: usize, reverse: bool) -> io::Result<(usize, bool)> {
    let mut a = Vec::with_capacity(N * AREA);
    let mut b = Vec::with_capacity(N * AREA);
    let mut ta = [0i64; N];
    let mut tb = [0i64; N];
    for (i, block) in window.iter().enumerate() {
        let (l, r) = if reverse { (2, phase) } else { (phase, 2) };
        a.extend_from_slice(&block[l].data);
        b.extend_from_slice(&block[r].data);
        ta[i] = block[l].pts;
        tb[i] = block[r].pts;
    }
    let mut out = [Pair::default(); N];
    // SAFETY: exactly N complete triples, N timestamps per input and an
    // exclusive N-element output. All slices remain live throughout the call.
    assert_eq!(window.len(), N);
    let n = unsafe {
        framealign_batch_v1(
            a.as_ptr(),
            N,
            b.as_ptr(),
            N,
            ta.as_ptr(),
            tb.as_ptr(),
            15,
            out.as_mut_ptr(),
            N,
        )
    };
    if !(0..=N as i32).contains(&n) {
        return Err(io::Error::new(ErrorKind::InvalidData, "matcher failure"));
    }
    let pairs = &out[..n as usize];
    Ok((
        pairs.len(),
        pairs.iter().all(|p| p.reference == p.candidate)
            && pairs.iter().any(|p| p.reference == (N / 2) as u32),
    ))
}

fn select(v: [(usize, bool); 2]) -> i32 {
    match v {
        [(n, true), (0, _)] if n >= VOTES => 0,
        [(0, _), (n, true)] if n >= VOTES => 1,
        _ => -1,
    }
}

// The competing search may be empty even if its central picture is closer.
// Use a quarter of the fast picture separation as a minimum advantage.
fn corroborated(block: &Triple, choice: i32) -> i32 {
    if !(0..=1).contains(&choice) {
        return -1;
    }
    let distance = |i: usize, j: usize| -> i64 {
        block[i].data[..1024]
            .iter()
            .zip(&block[j].data[..1024])
            .map(|(&x, &y)| (i64::from(x) - i64::from(y)).pow(2))
            .sum()
    };
    let k = choice as usize;
    if 4 * (distance(1 - k, 2) - distance(k, 2)) > distance(0, 1) {
        choice
    } else {
        -1
    }
}

fn probe(mut input: impl io::BufRead, mut output: impl Write, reverse: bool) -> io::Result<()> {
    let mut window = VecDeque::with_capacity(N);
    let mut index = 0u64;
    while !input.fill_buf()?.is_empty() {
        let triple = [
            read_frame(&mut input)?,
            read_frame(&mut input)?,
            read_frame(&mut input)?,
        ];
        window.push_back(triple);
        if window.len() == N {
            let decision = if clocks_ok(&window) {
                select([support(&window, 0, reverse)?, support(&window, 1, reverse)?])
            } else {
                -1
            };
            let checked = corroborated(&window[N / 2], decision);
            writeln!(
                output,
                "{} {} {}",
                index - (N / 2) as u64,
                decision,
                checked
            )?;
            window.pop_front();
        }
        index += 1;
    }
    output.flush()
}

fn main() -> io::Result<()> {
    let reverse = match std::env::args().skip(1).collect::<Vec<_>>().as_slice() {
        [] => false,
        [s] if s == "--reverse" => true,
        _ => {
            return Err(io::Error::new(
                ErrorKind::InvalidInput,
                "use --reverse or no arguments",
            ))
        }
    };
    probe(io::stdin().lock(), io::stdout().lock(), reverse)
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn abstain() {
        assert_eq!(select([(5, true), (0, false)]), -1);
        assert_eq!(select([(6, true), (1, false)]), -1);
        assert_eq!(select([(8, false), (0, false)]), -1);
        assert_eq!(select([(0, false), (6, true)]), 1);
        assert_eq!(select([(9, true), (0, false)]), 0);
    }
    #[test]
    fn no_forced_choice_on_ties() {
        let f = |n| Frame {
            pts: 0,
            data: [n; AREA],
        };
        let block = [f(0), f(200), f(100)];
        assert_eq!(corroborated(&block, 0), -1);
        assert_eq!(corroborated(&block, 1), -1);
        let block = [f(0), f(200), f(190)];
        assert_eq!(corroborated(&block, 0), -1);
        assert_eq!(corroborated(&block, 1), 1);
        assert_eq!(corroborated(&block, -1), -1);
    }
    #[test]
    fn partial_input_fails() {
        let bytes = vec![0u8; (AREA + 8) * 3 - 1];
        assert_eq!(
            probe(&bytes[..], Vec::new(), false).unwrap_err().kind(),
            ErrorKind::UnexpectedEof
        );
    }
    #[test]
    fn reject_broken_clocks() {
        let frame = |pts| Frame {
            pts,
            data: [0; AREA],
        };
        let mut w: VecDeque<_> = (0..N as i64)
            .map(|k| {
                [
                    frame(k * 33334),
                    frame(k * 33334 + 16667),
                    frame(k * 33334 + 80000),
                ]
            })
            .collect();
        assert!(clocks_ok(&w));
        w[5][2].pts += 2100;
        assert!(!clocks_ok(&w));
        w[5][2].pts -= 2100;
        w[3][0].pts = i64::MIN;
        assert!(!clocks_ok(&w));
    }
}
