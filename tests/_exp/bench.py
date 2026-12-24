"""Temporary benchmark for issue #123; removed before the pull request."""
import os, shutil, subprocess, sys, tempfile, time
from pathlib import Path

def med(f, n):
    ts = []
    for i in range(n):
        t = time.perf_counter(); f(i); ts.append((time.perf_counter() - t) * 1000)
    return sorted(ts)[n // 2]

def q(*a, **k):
    subprocess.run(a, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True, **k)

print("cpus", os.cpu_count(), "tmp", tempfile.gettempdir(), "git", shutil.which("git"), "py", sys.executable, sys._base_executable)
gits = {g for g in (shutil.which("git"), r"C:\Program Files\Git\cmd\git.exe", r"C:\Program Files\Git\mingw64\bin\git.exe") if g and os.path.isfile(g)}
for where in dict.fromkeys([tempfile.gettempdir(), r"C:\Windows\Temp", "D:\\"]):
    if not os.path.isdir(where):
        continue
    d = Path(tempfile.mkdtemp(dir=where)); r = d / "r"
    q("git", "init", "-q", "--template=", str(r))
    C = ("git", "-C", str(r), "-c", "user.name=t", "-c", "user.email=t@example.com")
    def commit(i, *o):
        (r / ("f%d%s" % (i, len(o)))).write_text(str(i)); q(*C, *o, "add", "-A"); q(*C, *o, "commit", "-qm", "m")
    print(where, "add+commit %.0f" % med(commit, 15), "nofsync %.0f" % med(lambda i: commit(i, "-c", "core.fsync=none"), 15),
          "status %.0f" % med(lambda i: q(*C, "status", "--porcelain"), 15),
          "copytree %.0f" % med(lambda i: shutil.copytree(r, d / ("c%d" % i)), 10),
          "write100 %.0f" % med(lambda i: [(d / ("w%d_%d" % (i, j))).write_text("x") for j in range(100)], 5))
for g in sorted(gits):
    print(g, "rev-parse %.0f ms" % med(lambda i: q(g, "--version"), 30))
print("venv python %.0f, base %.0f" % (med(lambda i: q(sys.executable, "-I", "-S", "-c", ""), 20), med(lambda i: q(sys._base_executable, "-I", "-S", "-c", ""), 20)))
for b in (r"C:\Program Files\Git\bin\bash.exe", r"C:\Program Files\Git\usr\bin\bash.exe"):
    if os.path.isfile(b):
        print(b, "%.0f" % med(lambda i: q(b, "-c", ":"), 20))
