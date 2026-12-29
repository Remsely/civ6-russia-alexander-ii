"""Exercise command boundaries without cooking or touching the user's Mods folder."""
import sys

import pytest

import build
import install


@pytest.fixture
def copies(tmp_path, monkeypatch):
    source, target = tmp_path / "source", tmp_path / "installed"
    manifest = install.MODINFO.name
    for folder in (source, target):
        (folder / "Data").mkdir(parents=True)
        (folder / manifest).write_bytes(b"<Mod><Files><File>Data/a.sql</File></Files></Mod>")
        (folder / "Data/a.sql").write_bytes(b"one\ntwo\n")
    monkeypatch.setattr(install, "MOD", source)
    monkeypatch.setattr(install, "MODINFO", source / manifest)
    monkeypatch.setattr(install, "TARGET", target)
    monkeypatch.setattr(build, "MOD", source)
    monkeypatch.setattr(build, "COOKER", source / manifest)
    monkeypatch.setattr(build, "cook", lambda: pytest.fail("unexpected cook"))
    monkeypatch.setattr(install.subprocess, "call", lambda *a: pytest.fail("unexpected subprocess"))
    monkeypatch.setattr(install.shutil, "rmtree", lambda *a, **kw: pytest.fail("unexpected removal"))
    monkeypatch.setattr(sys, "argv", ["install.py", "--check"])
    return source, target


@pytest.mark.parametrize("module,flags,code", [
    (install, ["--help"], 0), (build, ["--help"], 0),
    (install, ["--chek"], 2), (install, ["--rem"], 2),
    (install, ["--remove", "--check"], 2), (build, ["--no-instal"], 2),
])
def test_parse_before_actions(copies, monkeypatch, module, flags, code):
    monkeypatch.setattr(sys, "argv", [module.__name__, *flags])
    with pytest.raises(SystemExit) as exc:
        module.main()
    assert exc.value.code == code


def test_no_install(copies, monkeypatch):
    monkeypatch.setattr(sys, "argv", ["build.py", "--no-install"])
    monkeypatch.setattr(build, "cook", lambda: True)
    assert build.main() == 0


def test_compare_read_only(copies, capsys):
    source, target = copies
    assert install.main() == 0
    path = target / "Data/a.sql"
    for data, message in [(b"one\r\ntwo\n", "line endings only"), (b"one\nTWO\n", "different")]:
        path.write_bytes(data)
        assert install.main() == 1
        assert message in capsys.readouterr().out
        assert path.read_bytes() == data
    path.rename(target / "Data/extra.sql")
    (target / install.MODINFO.name).write_bytes(b"other manifest")
    assert install.main() == 1
    result = capsys.readouterr().out
    assert "missing installed" in result and "extra:" in result and "different:" in result
    assert not path.exists()
    (source / "Data/a.sql").unlink()
    assert install.main() == 1
    assert "missing source" in capsys.readouterr().out


def test_missing_installation(copies, monkeypatch):
    _, target = copies
    monkeypatch.setattr(install, "TARGET", target / "absent")
    assert install.main() == 1
    assert not install.TARGET.exists()


def test_invalid_manifest_path(copies):
    install.MODINFO.write_bytes(b"<Mod><Files><File>../outside</File></Files></Mod>")
    with pytest.raises(SystemExit, match="2"):
        install.main()
