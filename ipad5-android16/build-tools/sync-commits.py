"""Repo-local post-commit helper for the public J72t branch. No auto-staging."""
import os
import re
import subprocess
import sys
from pathlib import Path

BRANCH = "codex/j72t-android16"
DEST = "https://github.com/7877887787787887/iOS-repo.git"
# Only project sources. Keep local Xcode settings, provisioning and build products out.
IPAD_APP = {"ipad5-android16/ipad-app/" + p for p in (
    "J72Check.swift", "BundleCheck.swift", "Tests/CheckTests.swift", "J72Check.xcodeproj/project.pbxproj"
)}
SAFE = {".md", ".sh", ".py", ".c", ".cc", ".cpp", ".h", ".hpp", ".java", ".kt", ".xml",
        ".ps1", ".cmd", ".json", ".yml", ".yaml", ".config", ".patch", ".mk", ".bp",
        ".rc", ".inc", ".list", ".te", ".idc", ".txt", ".j72t", ".prop", ".gitignore",
        ".gitattributes", ".toml", ".rs", ".aidl", ".sha256"}
SENSITIVE = re.compile(
    rb"-----BEGIN [A-Z ]*PRIVATE KEY-----|\bgh[pousr]_[A-Za-z0-9]{25,}|github_pat_[\w]{25,}|"
    rb"\b(?:AKIA[A-Z0-9]{16}|tskey-[\w-]{18,})\b|://[^/\s:@]+:[^/\s@]+@|"
    rb"(?:C:[/\\]Users[/\\]|/mnt/[a-z]/Users/|/home/[^/\s]+/\.ssh/)|"
    rb"(?<![\w.])(?:100\.(?:6[4-9]|[7-9][0-9]|1[01]\d|12[0-7])|192\.168)\.\d+\.\d+\b|"
    rb"(?:ssh-ed25519|ssh-rsa) AAAA|(?:password|secret|api_key|access_token)\s*=\s*[\x22\x27][\w/+.-]{10,}|"
    rb"(?:ECID|UDID|serialnumber|wifi_password)\s*[:=]\s*[a-z0-9-]{6,}|"
    rb"\b[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}\b", re.I)


def git(*args):
    return subprocess.check_output(["git", *args], timeout=90)


def check_text(data, label):
    if b"\0" in data or SENSITIVE.search(data):
        raise ValueError("Possible private or binary data in " + label)
    data.decode("utf-8")


def audit(rev):
    if len(git("rev-list", "--parents", "-n1", rev).split()) != 2:
        raise ValueError("Review merge commits manually")
    check_text(git("show", "-s", "--format=%B", rev), "commit message")
    for line in git("diff-tree", "--no-commit-id", "--no-renames", "-r", "-z", "--name-only",
                    "--diff-filter=ACMT", rev).split(b"\0"):
        if not line:
            continue
        name = line.decode("utf-8")
        path = Path(name)
        if (not name.startswith(("ipad5-android16/", ".github/workflows/j72t"))
                or re.search(r"(^|/)(outputs|private|\.ssh|vendor-inputs|vendor-vulkan|secrets?|credentials)(/|$)", name, re.I)
                or name not in IPAD_APP and path.suffix.lower() not in SAFE and path.name not in
                {"j72t-preinit", "restore-volatile", ".gitattributes", ".gitignore", "file_contexts", "service_contexts"}):
            raise ValueError("Review path manually: " + name)
        field = git("--literal-pathspecs", "ls-tree", "-z", rev, "--", name).split(b"\t")[0]
        mode, kind, oid = field.split()
        if mode not in (b"100644", b"100755") or kind != b"blob":
            raise ValueError("Only regular files may sync")
        if int(git("cat-file", "-s", oid)) > 1048576:
            raise ValueError("Review large file manually: " + name)
        check_text(git("cat-file", "blob", oid), name)


def run():
    os.environ["GIT_TERMINAL_PROMPT"] = "0"
    os.environ["GCM_INTERACTIVE"] = "Never"
    if git("branch", "--show-current").decode().strip() != BRANCH:
        return
    if git("remote", "get-url", "--push", "--all", "origin").decode().splitlines() != [DEST]:
        raise ValueError("Unexpected push destination")
    head = git("rev-parse", "HEAD").strip().decode()
    ref = "refs/heads/" + BRANCH
    base = git("ls-remote", "--exit-code", "--refs", "origin", ref).split()[0].decode()
    if head == base:
        print("J72t already synced")
        return
    git("merge-base", "--is-ancestor", base, head)
    for rev in git("rev-list", base + ".." + head).decode().splitlines():
        audit(rev)
    if "--check" in sys.argv:
        print("J72t source check passed")
        return
    git("-c", "push.followTags=false", "push", "--recurse-submodules=no", "origin", head + ":" + ref)
    if git("ls-remote", "--exit-code", "--refs", "origin", ref).split()[0].decode() != head:
        raise ValueError("Remote verification failed")
    print("J72t synced", head)


if __name__ == "__main__":
    try:
        run()
    except (ValueError, OSError, subprocess.SubprocessError, IndexError) as error:
        print("J72t auto-sync stopped. Local commit retained.", error, file=sys.stderr)
        sys.exit(1)
