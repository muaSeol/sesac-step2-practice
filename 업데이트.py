#!/usr/bin/env python3
# /// script
# requires-python = ">=3.12"
# dependencies = []
# ///
"""실습 저장소 업데이트 도우미.

새 일차 자료가 올라왔다는 안내를 받았을 때, 또는 git pull 이 막히는 등 저장소가 꼬였을 때
저장소 폴더에서 아래 한 줄을 실행합니다.

    uv run 업데이트.py

하는 일
1. 서버의 새 자료를 받습니다. 배포된 원본 파일을 고쳤거나 지웠거나, 원본 폴더에서 commit 했거나,
   pull 이 충돌로 멈춘 상태여도 원본을 서버와 똑같이 되돌립니다. 되돌리기 전에 바뀐 파일은
   .백업/날짜_시각/ 에 그대로 보관합니다.
2. uv sync 로 파이썬 환경을 새 자료에 맞춥니다.
3. 내작업/ 폴더를 만들고, 아직 내작업/ 에 없는 일차 폴더를 복사합니다.
   저장소 맨 위에 .env 가 있으면 새로 복사한 일차 폴더에도 넣습니다.

내작업/ 폴더 안의 파일은 바꾸거나 지우지 않습니다.
(위의 script 블록 덕분에 pyproject.toml 이 꼬여 있어도 uv run 으로 이 파일을 실행할 수 있습니다.)
"""
import os
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

BRANCH = "main"
REMOTE = f"origin/{BRANCH}"
WORK = Path("내작업")
BACKUP_ROOT = Path(".백업")
DAY_FOLDER = re.compile(r"^day\d\d_")
WORK_IGNORE = ".env\n.env.*\n__pycache__/\n.ipynb_checkpoints/\n.DS_Store\n"


def git(*args):
    """git 명령을 실행하고 결과를 돌려줍니다."""
    return subprocess.run(["git", *args], capture_output=True, text=True, encoding="utf-8", errors="replace")


def names(result):
    """-z 로 받은 git 출력을 파일 이름 목록으로 바꿉니다(한글 이름이 깨지지 않습니다)."""
    return [name for name in result.stdout.split("\0") if name]


def fail(message, hint=""):
    """안내를 출력하고 멈춥니다."""
    print(f"\n[실패] {message}")
    if hint:
        print(f"   {hint}")
    print("\n해결되지 않으면 이 화면을 그대로 강사에게 보여 줍니다.")
    sys.exit(1)


def check_repo():
    """git 저장소인지, 다른 git 작업이 남긴 잠금 파일이 없는지 확인합니다."""
    if shutil.which("git") is None:
        fail("git 을 찾지 못했습니다.", "1일차 개발 환경 구축 문서대로 git 을 설치합니다.")
    if git("rev-parse", "--is-inside-work-tree").returncode != 0:
        fail("여기는 git 저장소가 아닙니다.", "ZIP 으로 받았다면 git clone 으로 다시 받습니다(README 의 시작하기).")
    lock = Path(git("rev-parse", "--git-path", "index.lock").stdout.strip())
    for _ in range(5):  # VS Code 의 git 이 잠깐 잠그는 경우를 기다립니다
        if not lock.exists():
            return
        time.sleep(1)
    lock.unlink()  # 끝난 git 작업이 남긴 잠금 파일을 지웁니다
    print("   남아 있던 git 잠금 파일(index.lock)을 지웠습니다")


def stop_unfinished():
    """충돌로 멈춘 pull, merge, rebase, cherry-pick 을 끝냅니다."""
    for state, command in [("MERGE_HEAD", ["merge", "--abort"]), ("CHERRY_PICK_HEAD", ["cherry-pick", "--abort"]),
                           ("rebase-merge", ["rebase", "--abort"]), ("rebase-apply", ["rebase", "--abort"])]:
        if Path(git("rev-parse", "--git-path", state).stdout.strip()).exists():
            if git(*command).returncode != 0 and command[0] == "rebase":
                git("rebase", "--quit")  # abort 가 안 되면 진행 상태만 지웁니다
            print(f"   멈춰 있던 git {command[0]} 작업을 끝냈습니다")


def changed_files():
    """서버 원본과 달라진 내 파일 목록을 돌려줍니다(서버에서만 바뀐 파일은 빼고)."""
    base = git("merge-base", "HEAD", REMOTE).stdout.strip()
    if base:  # 내가 고친 것, 지운 것, 원본 폴더에서 commit 한 것
        changed = names(git("diff", "--name-only", "-z", base))
    else:  # 엉뚱한 브랜치에 있으면 서버와 다른 파일 전부
        changed = names(git("diff", "--name-only", "-z", REMOTE))
    untracked = set(names(git("ls-files", "--others", "--exclude-standard", "-z")))
    incoming = set(names(git("ls-tree", "-r", "--name-only", "-z", REMOTE)))
    changed += sorted(untracked & incoming)  # 새 자료와 이름이 겹쳐 덮일 내 파일
    return sorted(set(changed))


def backup(files):
    """바뀐 파일을 .백업/날짜_시각/ 에 그대로 복사합니다."""
    dest = BACKUP_ROOT / datetime.now().strftime("%m%d_%H%M%S")
    saved = 0
    for rel in files:
        if Path(rel).is_file():
            (dest / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(rel, dest / rel)
            saved += 1
            print(f"   - {rel}")
    if saved:
        print(f"   바뀐 파일 {saved}개를 '{dest}' 에 보관했습니다. 필요한 내용은 내작업/ 으로 옮깁니다")


def pull():
    """서버의 새 자료를 받고, 원본 파일을 서버와 똑같이 맞춥니다."""
    print("1. 서버의 새 자료를 받습니다")
    check_repo()
    if git("fetch", "origin").returncode != 0:
        fail("서버에서 자료를 받지 못했습니다.", "인터넷 연결을 확인하고 다시 실행합니다.")
    if git("rev-parse", "--verify", REMOTE).returncode != 0:
        fail(f"서버에 '{BRANCH}' 브랜치가 없습니다.")
    stop_unfinished()
    files = changed_files()
    if files:
        print(f"   원본과 다른 파일 {len(files)}개가 있어 보관한 뒤 원본으로 되돌립니다")
        backup(files)
    # 다른 브랜치나 커밋에 있어도 main 으로 돌아와 서버와 똑같이 맞춥니다
    result = git("checkout", "-f", "-B", BRANCH, REMOTE)
    if result.returncode != 0:
        fail("원본으로 되돌리지 못했습니다.", result.stderr.strip())
    git("branch", f"--set-upstream-to={REMOTE}", BRANCH)
    print("   새 자료를 받았습니다")


def sync():
    """uv sync 로 파이썬 환경을 맞춥니다."""
    print("\n2. 파이썬 환경을 맞춥니다(uv sync)")
    uv = os.environ.get("UV") or shutil.which("uv")
    if not uv:
        fail("uv 를 찾지 못했습니다.", "터미널에서 uv sync 를 직접 실행합니다.")
    if subprocess.run([uv, "sync"]).returncode != 0:
        fail("uv sync 가 끝나지 않았습니다.", "VS Code 의 노트북 커널을 모두 끄고 다시 실행합니다. 그래도 막히면 .venv 폴더를 지우고 다시 실행합니다.")


def copy_days():
    """내작업/ 에 없는 일차 폴더를 복사합니다."""
    print("\n3. 새 일차 폴더를 내작업/ 에 복사합니다")
    WORK.mkdir(exist_ok=True)
    ignore = WORK / ".gitignore"
    if not ignore.exists():  # 내작업/ 을 내 저장소로 올릴 때 키 파일이 올라가지 않게 합니다
        ignore.write_text(WORK_IGNORE, encoding="utf-8")
    root_env = Path(".env")
    copied = []
    for day in sorted(p for p in Path(".").iterdir() if p.is_dir() and DAY_FOLDER.match(p.name)):
        target = WORK / day.name
        if target.exists():
            continue  # 이미 있는 일차 폴더는 건드리지 않습니다
        shutil.copytree(day, target, ignore=shutil.ignore_patterns(".ipynb_checkpoints", "__pycache__", ".env"))
        if root_env.is_file():
            shutil.copy2(root_env, target / ".env")  # 저장소 맨 위 .env 의 키를 함께 넣습니다
        copied.append(day.name)
    for name in copied:
        print(f"   - 내작업/{name}")
    if not copied:
        print("   새로 복사할 일차 폴더가 없습니다")
    if copied and not root_env.is_file():
        print("   저장소 맨 위에 .env 가 없어 키를 넣지 못했습니다. README 시작하기 ②를 봅니다")


def main():
    """받기, 환경 맞추기, 복사를 차례로 합니다."""
    os.chdir(Path(__file__).resolve().parent)  # 어디서 실행해도 저장소 폴더에서 일합니다
    print("실습 저장소 업데이트")
    print("-" * 40)
    pull()
    sync()
    copy_days()
    print("-" * 40)
    print("업데이트를 마쳤습니다. 실습은 내작업/ 안의 일차 폴더에서 합니다.")


if __name__ == "__main__":
    main()
