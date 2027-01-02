import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from subprocess import Popen, PIPE, STDOUT

if sys.platform != "win32":
    sys.exit(0)

with TemporaryDirectory() as folder:
    script = Path(folder, "gradle.ps1")
    source = Path(sys.argv[1]).read_text()
    assert "OpenCodeGradle" in source
    script.write_text(source.replace("OpenCodeGradle", Path(folder).name))
    jobs = []
    for index in range(2):
        root = Path(folder, str(index))
        root.mkdir()
        (root / "gradlew.bat").write_text(
            "@echo off\n"
            "mkdir ..\\busy 2>nul || exit /b 99\n"
            "echo %*\n"
            "ping -n 2 127.0.0.1 >nul\n"
            "rmdir ..\\busy\n"
            f"exit /b {index}\n"
        )
        jobs.append(Popen(["powershell", "-NoProfile", "-File", script, "gate", "--continue"],
                          cwd=root, stdout=PIPE, stderr=STDOUT, text=True))
    try:
        outputs = [job.communicate(timeout=45)[0] for job in jobs]
    finally:
        for job in jobs:
            if job.poll() is None:
                job.kill()
                job.wait()
    assert [job.returncode for job in jobs] == [0, 1], outputs
    assert any("Waiting for another" in text for text in outputs), outputs
    assert all("--max-workers=2 --no-parallel --build-cache -Dorg.gradle.daemon.idletimeout=600000 gate --continue" in text
               for text in outputs), outputs
    print("Cross-directory lock, limits, argument forwarding and exit codes passed")
