//! Isolated Sculta experiment. Read little-endian xyz float32, write new coordinates only.
#![forbid(unsafe_code)]
use sculta_core::{deform::taper_positions, math::Vec3, PolyMesh};
use std::io::{self, Write};
use std::{env, fs, time::Instant};

fn main() -> io::Result<()> {
    let args: Vec<_> = env::args_os().collect();
    if args.len() == 4 && args[1] == "stream" {
        return stream(&args[2], &args[3]);
    }
    assert!(args.len() == 4 && (args[1] == "cheek" || args[1] == "all"));
    let local = args[1] == "cheek";
    let mut bytes = fs::read(&args[2])?;
    assert!(!bytes.is_empty() && bytes.len() % 12 == 0 && bytes.len() <= 128 << 20);
    let start = Instant::now();
    let mut mesh = PolyMesh::new();
    let mut selected = Vec::new();
    let origin = if local { Vec3::new(0.065, 0.030, 0.881) } else { Vec3::ZERO };
    let get = |b: &[u8]| f32::from_le_bytes(b.try_into().unwrap()) as f64;
    for (i, p) in bytes.chunks_exact(12).enumerate() {
        let v = Vec3::new(get(&p[..4]), get(&p[4..8]), get(&p[8..]));
        assert!(v.is_finite());
        if local {
            let d = v - Vec3::new(0.092, 0.030, 0.895);
            let r2 = d.dot(d) / (0.014 * 0.014);
            if r2 >= 1.0 { continue; }
            selected.push((i, (1.0-r2).powi(2)));
        }
        mesh.verts.push(v - origin);
    }
    let factor = if local { 0.04 * mesh.aabb().size().z / 0.028 } else { 0.02 };
    let out = taper_positions(&mesh, 'z', factor).expect("Sculta taper");
    for (j, point) in out.iter().enumerate() {
        let (i, w) = if local { selected[j] } else { (j, 1.) };
        let v = mesh.verts[j];
        let adjusted = origin + v + (*point - v)*w;
        let offset = 12*i;
        for (c, x) in adjusted.to_array().iter().enumerate() {
            let at = offset + c*4;
            bytes[at..at+4].copy_from_slice(&(*x as f32).to_le_bytes());
        }
    }
    println!("selected {} kernel_ms {:.3}", out.len(), start.elapsed().as_secs_f64()*1000.);
    fs::File::create_new(&args[3])?.write_all(&bytes)
}

// Apply the same z taper in bounded memory. The two extra extent points
// keep Sculta's normalization constant across disconnected parts and chunks.
fn stream(input: &std::ffi::OsStr, output: &std::ffi::OsStr) -> io::Result<()> {
    use std::io::{Read, Seek};
    let mut file = fs::File::open(input)?;
    let len = file.metadata()?.len() as usize;
    assert!(len > 0 && len % 12 == 0);
    let mut buf = vec![0u8; 12*16384];
    let mut lo = f64::INFINITY;
    let mut hi = f64::NEG_INFINITY;
    let get = |b: &[u8]| f32::from_le_bytes(b.try_into().unwrap()) as f64;
    let mut left = len;
    while left > 0 {
        let n = left.min(buf.len());
        file.read_exact(&mut buf[..n])?;
        for v in buf[..n].chunks_exact(12) {
            let z = get(&v[8..]);
            assert!(z.is_finite());
            lo = lo.min(z);
            hi = hi.max(z);
        }
        left -= n;
    }
    file.rewind()?;
    let mut dst = fs::File::create_new(output)?;
    let mut mesh = PolyMesh::new();
    left = len;
    while left > 0 {
        let n = left.min(buf.len());
        file.read_exact(&mut buf[..n])?;
        mesh.verts.clear();
        for v in buf[..n].chunks_exact(12) {
            mesh.verts.push(Vec3::new(get(&v[..4]),get(&v[4..8]),get(&v[8..])));
        }
        mesh.verts.push(Vec3::new(0.,0.,lo));
        mesh.verts.push(Vec3::new(0.,0.,hi));
        let out = taper_positions(&mesh, 'z', 0.02).expect("Sculta taper");
        for (v, p) in buf[..n].chunks_exact_mut(12).zip(out) {
            v[..4].copy_from_slice(&(p.x as f32).to_le_bytes());
            v[4..8].copy_from_slice(&(p.y as f32).to_le_bytes());
        }
        dst.write_all(&buf[..n])?;
        left -= n;
    }
    Ok(())
}
