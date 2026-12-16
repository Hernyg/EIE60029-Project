"""scripts/init_local.py on an existing Project/.env (PR 19 review, item 5)."""

import importlib.util
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "init_local.py"
spec = importlib.util.spec_from_file_location("init_local", SCRIPT)
init_local = importlib.util.module_from_spec(spec)
spec.loader.exec_module(init_local)


def values(path):
    pairs = (line.split("=", 1) for line in path.read_text().splitlines() if "=" in line)
    return {key.strip(): value for key, value in pairs}


def test_an_empty_key_copied_from_the_example_is_filled_in(tmp_path):
    env = tmp_path / ".env"
    env.write_text("POSTGRES_PASSWORD=keep-me\nM1_CHECK_IN_SECRET=\n# M3_APP_PASSWORD=\n")
    init_local.initialize(env)
    filled = values(env)
    assert filled["POSTGRES_PASSWORD"] == "keep-me"
    assert len(filled["M1_CHECK_IN_SECRET"]) >= 32
    assert list(filled).count("M1_CHECK_IN_SECRET") == 1
    assert all(filled[key] for key in init_local.MODULE_KEYS)
    before = env.read_bytes()
    init_local.initialize(env)
    assert env.read_bytes() == before  # a rerun changes nothing


def test_an_empty_key_keeps_its_line_ending_and_export_form(tmp_path):
    env = tmp_path / ".env"
    env.write_bytes(b"export M1_CHECK_IN_SECRET=\r\nD_PORT=8000\r\n")
    init_local.initialize(env)
    lines = env.read_bytes().split(b"\r\n")
    assert lines[0].startswith(b"export M1_CHECK_IN_SECRET=") and len(lines[0]) > 40
    assert lines[1] == b"D_PORT=8000"
