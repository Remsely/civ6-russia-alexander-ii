"""Replay the geometry lab on a fresh isolated copy, using verified local Windows tools."""
from pathlib import Path
import shutil
import sys
import time
import uuid

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import harness as h
import harness_worker
import portrait_part

SCRATCH = h.ROOT/"art/build/scratch"
CORE = h.OUT/"bin/face_core.exe"
CLI = h.OUT/"bin/sculta.exe"
PIN = "2c959f10bcd75bbd3adfea23572dfdfa675b27ef103239bcf2b545638427be02"
SOURCE = "75d564e561d3bd0bc57429b58825921937731fb2c28706787b95e6fe5aeaaeab"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def main():
    require(h.sha(CORE) == PIN and h.sha(HERE/"face_core.rs") == SOURCE and
            h.sha(CLI) == portrait_part.BINARY_SHA, "Check local binaries and source pins")
    work = SCRATCH/("face-"+uuid.uuid4().hex)
    work.mkdir()
    print(work, flush=True)
    source = h.sha(h.MODEL)
    model = work/"copy.blend"
    shutil.copyfile(h.MODEL,model)
    require(source == h.sha(model), "Incomplete copy")
    metrics = {}
    exe = h.blender_path()

    def run(label, cmd, rust=False):
        log = work/(label+".log")
        with harness_worker.job(None, 2<<30) if rust else h.slot() as job:
            start = time.perf_counter()
            if rust:
                peak = harness_worker.run(job,cmd,log,work,60,label="Sculta")
            else:
                peak = h.run_blender(cmd,log)
            metrics[label] = [round((time.perf_counter()-start)*1000,2),peak]
        print(label, *metrics[label], flush=True)
        h.write(work/"metrics.json", metrics)

    def blender(script, *args, load=False, tag=None):
        cmd = [exe,"-b","--factory-startup","--disable-autoexec", *([model] if load else []),
               "-t","4","--python-exit-code","1","--python",HERE/("face_"+script+".py"),"--",work,*args]
        run(tag or "-".join((script,*args)),cmd)

    blender("scene",load=True)
    for mode in ("keys","solo","full"):
        blender("light",mode,load=mode=="full")
        require(h.sha(work/(mode+"-keys.f32")) == h.sha(work/"keys.f32"),"Keys differ")
    require(h.sha(work/"full-144.json")==h.sha(work/"solo-144.json"),"Body differs")
    for mode in ("mesh","four","all"):
        blender("layers",mode)
    require(len({h.sha(work/("layers-"+m+".json")) for m in ("mesh","four","all")})==1,
            "Mesh dependencies changed")
    for name in ("head","cage","tunic"):
        script = work/(name+"work.sculta")
        script.write_text(f'model = load("{name}.obj", yup=false) | deform("taper",axis=x,factor=0.02,subdivs=0)\n')
        for i in range(5):
            for engine in (("sculta","blender") if i%2==0 else ("blender","sculta")):
                tag = name+engine+str(i)
                if engine=="sculta":
                    # Diagnostic output of an open surface is never sent back to Blender.
                    run(tag,[CLI,"eval","--allow-import-dir",work,"--out",script.with_suffix(".obj"),
                             "--no-strict",script],True)
                else:
                    blender("obj",name,tag=tag)
    for name in ("base","surface","all"):
        target = work/(name+"-rust-0.f32")
        for i in range(5):
            modes = ("cheek",) if name!="all" else (("stream","all") if i%2 else ("all","stream"))
            for mode in modes:
                tag = name+mode+str(i)
                out = target if not target.exists() else work/(tag+".f32")
                run(tag,[CORE,mode,work/(name+".f32"),out],True)
                if out!=target:
                    require(h.sha(out)==h.sha(target), "Inconsistent Rust result")
                    out.unlink()
    blender("validate","baseline")
    blender("validate","rig",load=True)
    blender("copy",load=True)
    require(source == h.sha(h.MODEL) == h.sha(model), "Scene changed")
    print("Probe:", work/"cheek-probe.blend")


if __name__ == "__main__":
    main()
