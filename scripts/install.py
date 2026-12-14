"""Link a local checkout without overwriting an existing installation."""

import argparse
import os
import subprocess
from pathlib import Path

root = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser()
parser.add_argument(
    "--skills-dir",
    type=Path,
    default=Path(os.getenv("CODEX_HOME", "~/.codex")) / "skills",
)
args = parser.parse_args()
dest = args.skills_dir.expanduser().absolute() / "thu-learn"
if (dest.exists() or dest.is_symlink()) and dest.resolve() != root:
    raise SystemExit(f"Refusing to replace {dest}")
subprocess.run(["uv", "sync", "--frozen", "--no-dev"], cwd=root, check=True)
dest.parent.mkdir(parents=True, exist_ok=True)
if not dest.exists():
    dest.symlink_to(root, target_is_directory=True)
print(f"Installed {dest} -> {root}")
