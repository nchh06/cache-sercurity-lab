"""Prepare a read-only-source Docker lab for the defensive backend."""

import argparse
from hashlib import sha256
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory


BASE_REVISION = "3379d4a7b36680764a34e7dc817cc3c94c244764"
SOURCE_DIR = "2025/web/cache-it-to-win-it"
SOURCE_DIGESTS = {
    "app.py": "6f6f35e29bbbe3cae76761d55e4bd2cc5eecbe7421f037036de2316acffc5084",
    "init.sql": "f5a5d5389fe45a651cd889eddd4aa5ceb863876e61497125490191b57554b9dc",
}
PATCH = Path(__file__).with_name("backend-mitigation.patch").resolve()


def prepare(output: Path) -> Path:
    output = output.resolve()
    if not output.is_dir() or any(output.iterdir()):
        raise ValueError("Use an existing, empty output directory.")
    upstream = Path(os.environ.get("CTF_UPSTREAM_REPO", "~/ctf-upstream/lactf-archive")).expanduser()
    git_env = {name: value for name, value in os.environ.items() if not name.startswith("GIT_")}
    git_env.update({"GIT_NO_LAZY_FETCH": "1", "GIT_ALLOW_PROTOCOL": ""})

    with TemporaryDirectory(prefix="cache-backend-stage-") as staging:
        stage = Path(staging)
        for name, expected in SOURCE_DIGESTS.items():
            data = subprocess.check_output(
                ["git", "--no-replace-objects", "-C", str(upstream), "cat-file", "blob",
                 f"{BASE_REVISION}:{SOURCE_DIR}/{name}"],
                env=git_env, stderr=subprocess.PIPE, timeout=10,
            )
            if sha256(data).hexdigest() != expected:
                raise ValueError(f"Unexpected source digest for {name}.")
            (stage / name).write_bytes(data)
        git_env["GIT_CEILING_DIRECTORIES"] = str(stage.parent)
        subprocess.run(
            ["git", "apply", "--include=app.py", "--include=init.sql", str(PATCH)],
            cwd=stage, env=git_env, capture_output=True, check=True, timeout=10,
        )
        data = {name: (stage / name).read_bytes() for name in SOURCE_DIGESTS}
        if any(sha256(contents).hexdigest() == SOURCE_DIGESTS[name] for name, contents in data.items()):
            raise ValueError("The patch must update both app.py and init.sql.")
        for name, contents in data.items():
            with (output / name).open("xb") as handle:
                handle.write(contents)
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    try:
        output = prepare(args.output_dir)
    except (OSError, subprocess.SubprocessError, ValueError) as error:
        parser.exit(2, f"Unable to prepare the patched lab: {error}\n")
    print(f"Base revision: {BASE_REVISION}")
    print(f"Patch SHA-256: {sha256(PATCH.read_bytes()).hexdigest()}")
    print(f"Prepared source directory: {output}")


if __name__ == "__main__":
    main()
