"""Link the repository's skills into per-user agent directories."""
import argparse
import os
from pathlib import Path
import subprocess
import sys

def link(target, entry):
    if os.name == "nt":
        env = dict(os.environ, SKILL_LINK_SOURCE=str(target), SKILL_LINK_ENTRY=str(entry))
        subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
                        "$ErrorActionPreference='Stop'; New-Item -ItemType Junction -Path $env:SKILL_LINK_ENTRY -Target $env:SKILL_LINK_SOURCE | Out-Null"],
                       env=env, check=True)
    else:
        entry.symlink_to(target, target_is_directory=True)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="report state without writing")
    parser.add_argument("--library", type=Path, help="also link into a local shared library")
    args = parser.parse_args()
    source = Path(__file__).resolve().parents[1] / "skills"
    roots = [Path.home() / d / "skills" for d in (".agents", ".dsh", ".claude")]
    if args.library:
        roots.append(args.library.resolve())
    problems = False
    for target in sorted(source.iterdir()):
        if not (target / "SKILL.md").is_file():
            continue
        for root in roots:
            dst = root / target.name
            if os.path.lexists(dst):
                if dst.exists() and dst.samefile(target):
                    state = "linked"
                else:
                    state = "conflict"
                    problems = True
            elif args.check:
                state = "missing"
                problems = True
            else:
                root.mkdir(parents=True, exist_ok=True)
                link(target, dst)
                state = "linked"
            print(f"{state:8} {dst}")
    return 1 if problems else 0

if __name__ == "__main__":
    sys.exit(main())
