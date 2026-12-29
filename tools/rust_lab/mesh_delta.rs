#![forbid(unsafe_code)]
// Compare two or more matching NumPy mesh dumps in one bounded-memory pass.
// Only np.save little-endian float32 C-contiguous (N, 3) v1.0 files are accepted.
use std::env;
use std::ffi::OsStr;
use std::fs::File;
use std::io::{self, Read};

fn invalid(message: &str) -> io::Error {
    io::Error::new(io::ErrorKind::InvalidData, message)
}

fn mesh(path: &OsStr) -> io::Result<(File, usize)> {
    let mut input = File::open(path)?;
    let mut prefix = [0; 10];
    input.read_exact(&mut prefix)?;
    if &prefix[..8] != b"\x93NUMPY\x01\x00" {
        return Err(invalid("expected NPY 1.0"));
    }
    let size = usize::from(u16::from_le_bytes([prefix[8], prefix[9]]));
    if size > 4096 {
        return Err(invalid("header too large"));
    }
    let mut buf = vec![0; size];
    input.read_exact(&mut buf)?;
    let header = std::str::from_utf8(&buf).map_err(|_| invalid("invalid NPY header"))?;
    let count = header.trim_end()
        .strip_prefix("{'descr': '<f4', 'fortran_order': False, 'shape': (")
        .and_then(|s| s.strip_suffix(", 3), }"))
        .and_then(|s| s.parse::<usize>().ok())
        .filter(|&n| n > 0)
        .ok_or_else(|| invalid("expected np.save float32 (N, 3) in C order"))?;
    let expected = count.checked_mul(12).and_then(|n| n.checked_add(10 + size));
    if expected != Some(input.metadata()?.len() as usize) {
        return Err(invalid("payload length mismatch"));
    }
    Ok((input, count))
}

fn xyz(p: &[u8]) -> [f64; 3] {
    std::array::from_fn(|i| {
        let j = 4 * i;
        f32::from_le_bytes([p[j], p[j+1], p[j+2], p[j+3]]) as f64
    })
}

fn compare(left: &OsStr, right: &OsStr) -> io::Result<()> {
    let (mut a, n) = mesh(left)?;
    let (mut b, m) = mesh(right)?;
    if n != m {
        return Err(invalid("different vertex counts"));
    }
    const BLOCK: usize = 16384;
    let (mut x, mut y) = (vec![0; BLOCK * 12], vec![0; BLOCK * 12]);
    let (mut changed, mut argmax, mut peak, mut total) = (0usize, 0usize, 0f64, 0f64);
    for start in (0..n).step_by(BLOCK) {
        let end = (n - start).min(BLOCK) * 12;
        a.read_exact(&mut x[..end])?;
        b.read_exact(&mut y[..end])?;
        for (i, (p, q)) in x[..end].chunks_exact(12).zip(y[..end].chunks_exact(12)).enumerate() {
            if p == q {
                if xyz(p).iter().all(|v| v.is_finite()) { continue; }
                return Err(invalid("non-finite coordinates"));
            }
            let [ax, ay, az] = xyz(p);
            let [bx, by, bz] = xyz(q);
            let (dx, dy, dz) = (ax - bx, ay - by, az - bz);
            let dist = (dx * dx + dy * dy + dz * dz).sqrt();
            if !dist.is_finite() {
                return Err(invalid("non-finite coordinates"));
            }
            if dist > 0.0 {
                changed += 1;
                if dist > peak {
                    peak = dist;
                    argmax = start + i;
                }
                total += dist;
            }
        }
    }
    println!("{n} {changed} {argmax} {peak} {}", total / n as f64);
    Ok(())
}

fn main() -> io::Result<()> {
    let mut args = env::args_os().skip(1);
    let anchor = args.next().ok_or_else(|| invalid("usage: mesh_delta reference.npy target.npy ..."))?;
    if anchor == "--pairs" {
        if args.len() == 0 || args.len() % 2 != 0 {
            return Err(invalid("usage: mesh_delta --pairs left.npy right.npy ..."));
        }
        while let (Some(left), Some(right)) = (args.next(), args.next()) {
            compare(&left, &right)?;
        }
        return Ok(());
    }
    if args.len() == 0 {
        return Err(invalid("at least one target required"));
    }
    for target in args {
        compare(&anchor, &target)?;
    }
    Ok(())
}
