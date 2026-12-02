import argparse
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

from . import ctf_adapter, patched_fixture, ttl_adapter
from .http import local_origin


_SCENARIOS = {
    "cache-it-to-win-it": {
        "cache-reuse": (ctf_adapter.check_cache_reuse, ctf_adapter.CACHE_SIGNAL, "black-box"),
        "input-rejection": (patched_fixture.check_input_rejection, patched_fixture.SOURCE, "white-box"),
    },
    "cache-ttl-demo": {"cache-reuse": (ttl_adapter.check_cache_reuse, ttl_adapter.CACHE_SIGNAL, "black-box")},
}
_EXIT_CODES = {"PASS": 0, "FAIL": 1, "NOT_EVALUATED": 2}
_VIETNAM_TIME = timezone(timedelta(hours=7))


def _target_revision(value: str) -> str:
    if not re.fullmatch(r"[0-9a-fA-F]{40}", value):
        raise argparse.ArgumentTypeError("Provide the full 40-character target commit")
    return value.lower()


def _lab_origin(value: str) -> str:
    try:
        return local_origin(value)
    except ValueError:
        raise argparse.ArgumentTypeError("Use a loopback HTTP origin with a valid port") from None


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--adapter", choices=_SCENARIOS, required=True)
    parser.add_argument("--scenario", required=True)
    parser.add_argument("--url", type=_lab_origin, help="loopback address for HTTP scenarios")
    parser.add_argument("--target-revision", type=_target_revision, required=True)
    parser.add_argument("--patch-profile", choices=("input-only", "backend"),
                        help="patch to verify with input-rejection (default: input-only)")
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args(argv)

    scenarios = _SCENARIOS[args.adapter]
    if args.scenario not in scenarios:
        parser.error(f"Available scenarios for {args.adapter}: {', '.join(scenarios)}")
    run, source, mode = scenarios[args.scenario]
    if mode == "black-box" and args.url is None:
        parser.error("--url is required for HTTP scenarios")
    if mode == "white-box" and args.url is not None:
        parser.error("Omit --url when running the in-process patched fixture")
    if args.patch_profile is not None and mode != "white-box":
        parser.error("--patch-profile is only available for input-rejection")
    if args.patch_profile == "backend":
        run = patched_fixture.check_backend_rejection

    try:
        args.output_dir.mkdir(parents=True, exist_ok=True)
        output = args.output_dir / "results.jsonl"
        if output.exists() or output.is_symlink():
            raise FileExistsError
        with TemporaryDirectory(prefix=".cache-tester-", dir=args.output_dir) as work_dir:
            patch_digest = None
            if mode == "white-box":
                result, patch_digest = run(args.target_revision)
            else:
                result = run(args.url)
            report = {
                "schema_version": 1,
                "adapter": args.adapter,
                "scenario": args.scenario,
                "target_revision": args.target_revision,
                "mode": mode,
                "source": source,
                "time": datetime.now(_VIETNAM_TIME).isoformat(timespec="seconds"),
                "expected": result.expected,
                "actual": result.actual,
                "status": result.status,
            }
            if result.reason is not None:
                report["reason"] = result.reason
            if patch_digest is not None:
                report["patch_sha256"] = patch_digest
            staged = Path(work_dir) / "report.jsonl"
            staged.write_text(json.dumps(report) + "\n", encoding="utf-8")
            output.hardlink_to(staged)
    except FileExistsError:
        print("Use a new output directory to preserve the existing report.", file=sys.stderr)
        return 2
    except OSError:
        print("Could not write the results report.", file=sys.stderr)
        return 2

    detail = f" ({result.reason})" if result.reason else ""
    print(f"{args.scenario} {result.status}{detail}")
    return _EXIT_CODES[result.status]


if __name__ == "__main__":
    raise SystemExit(main())
