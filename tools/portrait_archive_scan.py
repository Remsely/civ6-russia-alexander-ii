"""Read-only inventory of old portraits and Blender Library records. Python 3.14."""
import sys
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
import csv
import gzip
import io
import json
import os
from pathlib import Path
import struct
import uuid

import clean_art_build as c


def scenes():
    for root in (c.ROOT/"art/3d", c.BUILD/"head-v250", c.BUILD/"rebuild-1860s"):
        if not root.is_dir():
            continue
        if root.resolve() != root or c.linked(root.lstat()):
            raise ValueError(f"Redirected directory: {root}")
        for path, _ in c.files(root):
            if path.suffix.lower() in {".blend", ".blend1"}:
                yield path


def blocks(stream):
    """The project's 64-bit, little-endian v3/v4 files only. Do not follow saved pointers."""
    version = stream.read(12)
    if not version.startswith(b'BLENDER-v') or len(version) != 12:
        raise ValueError(f"Unsupported Blender header {version!r}")
    header = struct.Struct("<4sIQII")
    while True:
        code, size, _, _, _ = header.unpack(stream.read(header.size))
        if code == b"ENDB":
            return
        if size > 131072:
            if code.rstrip(b'\0') == b'LI':
                raise ValueError("Unexpected Library layout")
            while size:
                part = min(size, 2**20)
                if len(stream.read(part)) != part:
                    raise EOFError("Truncated block")
                size -= part
            continue
        data = stream.read(size)
        if len(data) != size:
            raise EOFError("Truncated block")
        yield code.rstrip(b'\0'), data


def references(stream):
    """Keep provenance strings separate from actual Library ID paths."""
    paths = set()
    owner = ""
    for code, data in blocks(stream):
        if code != b'DATA':
            owner = code.decode("ascii", "replace")
        if code == b'DATA' and len(data) > 4096:
            continue
        if b'.blend' not in data.lower() and code != b'LI':
            continue
        matched = False
        for field in data.split(b'\0'):
            if field.lower().endswith((b'.blend', b'.blend1')):
                path = field.decode("utf8", "replace").replace('\\', '/')
                if "/" in path:
                    paths.add((owner, "data" if code == b'DATA' else "id", path))
                    matched = True
        if code == b'LI' and not matched:
            raise ValueError("Unresolved Library ID")
    return sorted(paths)


def scan(path):
    from compression import zstd
    before = path.stat()
    info = dict(scene=path.relative_to(c.ROOT).as_posix(), size=before.st_size,
                mtime=before.st_mtime_ns)
    try:
        with path.open("rb") as stream:
            magic = stream.read(4)
        if magic == b"\x28\xb5\x2f\xfd":
            opener = zstd.open
        elif magic.startswith(b"\x1f\x8b"):
            opener = gzip.open
        else:
            opener = open
        with opener(path, "rb") as raw, io.BufferedReader(raw, 2**20) as stream:
            info["paths"] = references(stream)
        if path.stat().st_mtime_ns != before.st_mtime_ns:
            raise ValueError("Changed during inspection")
    except (OSError, EOFError, ValueError, struct.error, zstd.ZstdError) as error:
        info["error"] = str(error)
    return info


def target(source, name):
    """Resolve Blender // lexically. Never open the path from the scene."""
    if name.startswith("//"):
        path = source.parent/name[2:]
    elif Path(name).is_absolute():
        path = Path(name)
    else:
        return None
    path = Path(os.path.normpath(path))
    return path if path.is_relative_to(c.ROOT) else None


H = "art/build/head-v250/"
R = "art/build/rebuild-1860s/"
FIXED = {
    "art/3d/rebuild_1860s/alexander_foundation.blend": "Основа сборки",
    "art/3d/rebuild_1860s/alexander_portrait.blend": "Активный портрет",
    "art/3d/alexander_leader.blend": "Игровой экспорт и эталон",
    H+"portrait-detail-review/reviewed/Alexander_II_Head_v250.blend": "Контроль Human",
    H+"orbit-and-uniform/verified/Alexander_II_Head_v250.blend": "Предыдущая проверенная голова",
    H+"harness-stage6/Alexander-II-checkpoint.blend": "Копия контроля для сравнения Blender",
    R+"infraorbital/alexander_lower_eyelids.blend": "Откат портрета",
    R+"brow-character/alexander_brows_and_eyes.blend": "Опубликованная копия портрета",
    R+"body-source/body-normalized.blend": "Исходник face_build",
    R+"face.blend": "Вход отдельной сборки foundation из README",
    R+"body-source/human-base-meshes-bundle-v1.4.1/human_base_meshes_bundle.blend": "Исходник body_build и face_build",
}
DEFAULTS = {R+name+".blend" for name in ("lower-dress", "tunic", "scalp-waves", "whiskers-groom")}


def role(scene, linked, failed, old):
    if scene in FIXED:
        return "Сохранить", FIXED[scene]
    if scene.startswith(H+"harness-stage6/") and ("/portable/" in scene or "/config/" in scene):
        return "Среда", "Профиль или встроенный ресурс Blender"
    if failed:
        return "Не проверено", "Ошибка чтения"
    if linked:
        return "Сохранить", "Вход внешней библиотеки Blender"
    if scene.startswith("art/3d/"):
        return "Сохранить", "Исходная сцена или резервная копия"
    if scene in DEFAULTS:
        return "Отдельный запуск", "Значение по умолчанию assemble_portrait.py"
    relative = Path(scene).relative_to("art/build")
    if c.CHECKPOINT.search(scene) or scene.endswith(".blend1") or "/body-source/" in scene:
        return "Архив с защитой", "Признак контрольной точки, исходника или резервной копии в имени"
    if old and c.retired_reason(relative):
        return "Закрытая проба", "Не входит в сборку от foundation"
    if scene.startswith(H) and scene.lower().endswith("_wip.blend"):
        return "Черновик Human", "Промежуточный WIP старой головы вне текущей сборки"
    if scene.startswith(R) and relative.name.lower().startswith("candidate"):
        return "Кандидат 1860-х", "Отдельная проба вне текущей сборки"
    return "История", "Не требуется для восьми этапов, ценность для старых работ не установлена"


def report(rows, output):
    incoming = defaultdict(set)
    notes = defaultdict(set)
    for row in rows:
        for kind, field, name in row.get("paths", []):
            dest = target(c.ROOT/row["scene"], name)
            if dest is not None:
                bucket = incoming if (kind, field) == ("LI", "id") else notes
                bucket[dest].add(row["scene"])
    totals = Counter()
    groups = defaultdict(list)
    for row in rows:
        if row.get("sha256"):
            groups[row["sha256"]].append(row["scene"])
    with output.open("x", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream, delimiter="\t")
        writer.writerow(["Роль", "Причина", "МиБ", "Путь", "Входящих Library",
                         "Упоминаний в других блоках (сцен)", "Совпадения SHA-256", "SHA-256", "Ошибка"])
        for row in sorted(rows, key=lambda x: x["scene"]):
            name = row["scene"]
            path = c.ROOT/name
            info = path.stat()
            created = getattr(info, "st_birthtime", info.st_ctime if os.name == "nt" else 0)
            label, why = role(name, bool(incoming[path]), "error" in row,
                              max(created, info.st_mtime) < c.RETIRED_BEFORE)
            if label in {"Закрытая проба", "История", "Черновик Human", "Кандидат 1860-х"} and any(
                    (parent/".keep").exists() for parent in path.parents if parent.is_relative_to(c.BUILD)):
                label, why = "Сохранить", "Защищённая папка .keep"
            if name.startswith((H, R)):
                totals[label, "files"] += 1
                totals[label, "bytes"] += row["size"]
            same = sorted(set(groups.get(row.get("sha256"), [])) - {name})
            writer.writerow([label, why, round(row["size"]/2**20, 3), name, len(incoming[path]),
                             len(notes[path]), " | ".join(same), row.get("sha256", ""), row.get("error", "")])
    for key in sorted({label for label, _ in totals}):
        print(f"{key}: {totals[key, 'files']} files, {totals[key, 'bytes']/2**30:.3f} GiB")
    print("Read failures including unsupported formats:", sum("error" in r for r in rows))
    print("Inventory only. Dynamic paths and independent historical workflows require separate review.")
    print(output)


def main():
    import hashlib
    if sys.version_info < (3, 14):
        raise SystemExit("Use Python 3.14+ for standard-library Zstandard support")
    work = c.BUILD/"harness"/("history-"+uuid.uuid4().hex)
    work.mkdir(parents=True)
    c.check_directory(work)
    inputs = list(scenes())
    print(work, len(inputs), "files", flush=True)

    def inspect(path):
        row = scan(path)
        with path.open("rb") as stream:
            row["sha256"] = hashlib.file_digest(stream, "sha256").hexdigest()
        return row

    rows = []
    with (work/"sources.jsonl").open("x", encoding="utf-8") as out, ThreadPoolExecutor(2) as pool:
        for row in pool.map(inspect, inputs):
            rows.append(row)
            print(json.dumps(row), file=out, flush=True)
            if len(rows) % 50 == 0:
                print(len(rows), "/", len(inputs), flush=True)
    for path, row in zip(inputs, rows, strict=True):
        info = path.stat()
        if info.st_size != row["size"] or info.st_mtime_ns != row["mtime"]:
            raise ValueError(f"Changed during scan: {path}")
    if set(inputs) != set(scenes()):
        raise ValueError("Scene list changed during scan")
    report(rows, work/"history.tsv")


if __name__ == "__main__":
    main()
