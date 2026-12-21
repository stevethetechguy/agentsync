"""Temporary, Windows only: which folder names cmd.exe /C can run a program from, as Codex calls it. Removed once read."""

import os
import shutil
import subprocess
import sys

import pytest


@pytest.mark.skipif(os.name != "nt", reason="cmd.exe is Windows'")
def test_which_folder_names_cmd_runs_a_program_from(tmp_path):
    cmd = os.environ.get("COMSPEC", rf"{os.environ['SystemRoot']}\System32\cmd.exe")
    where = rf"{os.environ['SystemRoot']}\System32\where.exe"

    def run(args):
        ran = subprocess.run(args, cwd=tmp_path, capture_output=True, encoding="utf-8", errors="replace")
        return f"{ran.returncode} {ran.stdout.strip()[:50]!r} {ran.stderr.strip()[:80]!r}"

    lines = [f"chcp: {run([cmd, '/C', 'chcp'])}", f"python: {sys.version}", f"tmp: {tmp_path}"]
    for name in ["plain", "a b", "José", "O'Brien", "Sam O'Brien José", "Sam OBrien Jose", "Jose's"]:
        folder = tmp_path / name
        folder.mkdir()
        shutil.copy(where, folder / "where.exe")
        subprocess.run([sys.executable, "-m", "venv", "--without-pip", str(folder / "venv")], check=True)
        lines.append(f"--- {name!r}: dir -> {run(f'"{cmd}" /C "dir /b "{folder}""')}")
        for label, program, arg in [("where", folder / "where.exe", "cmd"), ("venv", folder / "venv/Scripts/python.exe", "-V")]:
            lines.append(f"  {label:5} direct      -> {run([str(program), arg])}")
            lines.append(f"  {label:5} cmd quoted  -> {run(f'"{cmd}" /C ""{program}" {arg}"')}")
            lines.append(f"  {label:5} cmd list    -> {run([cmd, '/C', f'"{program}" {arg}'])}")
            lines.append(f"  {label:5} cmd /S      -> {run(f'"{cmd}" /S /C ""{program}" {arg}"')}")
    pytest.fail("\n" + "\n".join(lines))
