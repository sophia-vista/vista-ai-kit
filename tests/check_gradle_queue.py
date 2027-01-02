import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from subprocess import Popen, PIPE, STDOUT, check_output

if sys.platform != "win32":
    sys.exit(0)

with TemporaryDirectory() as folder:
    env = dict(os.environ, LOCALAPPDATA=folder)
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
                          cwd=root, stdout=PIPE, stderr=STDOUT, text=True, env=env))
    try:
        outputs = [job.communicate(timeout=45)[0] for job in jobs]
    finally:
        for job in jobs:
            if job.poll() is None:
                job.kill()
                job.wait()
    assert [job.returncode for job in jobs] == [0, 1], outputs
    assert any("Waiting for another" in text for text in outputs), outputs
    monitor = Path(folder, "gradle-status.ps1")
    monitor.write_text(Path(sys.argv[1]).with_name(monitor.name).read_text().replace("OpenCodeGradle", Path(folder).name))
    status = check_output(["powershell", "-NoProfile", "-File", monitor, "-Once"], env=env, text=True)
    assert "Idle" in status and "Waiting   0" in status, status
    assert "Passed 0" in status or "Failed(1) 1" in status, status
    assert not list(Path(folder).rglob("*.job"))
    import ctypes
    kernel = ctypes.WinDLL("kernel32")
    kernel.CreateMutexW.restype = ctypes.c_void_p
    handle = ctypes.c_void_p(kernel.CreateMutexW(None, True, "Local\\" + Path(folder).name))
    assert handle
    try:
        busy = check_output(["powershell", "-NoProfile", "-File", monitor, "-Once"], env=env, text=True)
        assert "Idle" not in busy and ("Busy" in busy or "estimated" in busy), busy
    finally:
        kernel.ReleaseMutex(handle)
        kernel.CloseHandle(handle)
    assert all("--max-workers=2 --no-parallel --build-cache -Dorg.gradle.daemon.idletimeout=600000 gate --continue" in text
               for text in outputs), outputs
    print("Cross-directory lock, limits, argument forwarding and exit codes passed")
