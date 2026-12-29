"""Laptop: publish today's ready/<day> folder to the throw-away git branch 'ready' (force-pushed, so the repo never grows).
Usage: python -m src.ready_push"""
import os
import shutil
import subprocess
import tempfile
from datetime import datetime, timedelta, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def run(*cmd, cwd):
    subprocess.run(cmd, cwd=cwd, check=True)


def main():
    day = datetime.now(timezone(timedelta(hours=5, minutes=30))).strftime("%Y-%m-%d")
    src = os.path.join(ROOT, "ready", day)
    if not os.path.isdir(src):
        print("nothing to send today")
        return
    url = subprocess.run(["git", "remote", "get-url", "origin"], cwd=ROOT, capture_output=True, text=True,
                         check=True).stdout.strip()
    tmp = tempfile.mkdtemp(prefix="ready_")
    try:
        shutil.copytree(src, os.path.join(tmp, "ready", day))
        run("git", "init", "-q", cwd=tmp)
        run("git", "-c", "user.name=laptop", "-c", "user.email=laptop@users.noreply.github.com",
            "add", "-A", cwd=tmp)
        run("git", "-c", "user.name=laptop", "-c", "user.email=laptop@users.noreply.github.com",
            "commit", "-q", "-m", f"ready {day}", cwd=tmp)
        run("git", "push", "-q", "-f", url, "HEAD:refs/heads/ready", cwd=tmp)
        print("pushed ready/" + day)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
