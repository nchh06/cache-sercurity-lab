import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import csv
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
from math import ceil
import os
from pathlib import Path
import platform
from secrets import token_hex
from statistics import median, mean
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Barrier, BrokenBarrierError
from time import perf_counter_ns, sleep
from uuid import UUID

from patched.prepare_backend import BASE_REVISION, PATCH, SOURCE_DIGESTS, SOURCE_DIR, prepare
from tools.cache_security_tester.__main__ import main as tester
from tools.cache_security_tester.ctf_adapter import _ChallengePage
from tools.cache_security_tester.http import HttpSession


ROOT = Path(__file__).resolve().parents[1]
REFERENCE = ROOT / "evidence/challenge-functional-tests/phase7-patched-docker.json"
TIMEZONE = timezone(timedelta(hours=7))
WARMUP = 3
MIN_P95 = 50
REWARD = "local-reward-only"


def timestamp():
    return datetime.now(TIMEZONE).isoformat(timespec="seconds")


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


@dataclass
class Sample:
    version: str
    cache_state: str
    iteration: int
    elapsed_ms: float
    http: int | None
    cache: str


def summarize(samples):
    latency = sorted(row.elapsed_ms for row in samples if row.http == 200)
    errors = len(samples) - len(latency)
    return {
        "samples": len(samples),
        "errors": errors,
        "error_rate": errors / len(samples),
        "hit": sum(row.cache == "HIT" for row in samples),
        "miss": sum(row.cache == "MISS" for row in samples),
        "successful_samples": len(latency),
        "mean_ms": round(mean(latency), 3) if latency else None,
        "median_ms": round(median(latency), 3) if latency else None,
        "p95_ms": round(latency[ceil(0.95 * len(latency)) - 1], 3) if len(latency) >= MIN_P95 else None,
    }


def prepare_original(output):
    upstream = Path(os.environ.get("CTF_UPSTREAM_REPO", "~/ctf-upstream/lactf-archive")).expanduser()
    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    env.update(GIT_NO_LAZY_FETCH="1", GIT_ALLOW_PROTOCOL="")
    for name, expected in SOURCE_DIGESTS.items():
        source = subprocess.check_output(
            ["git", "--no-replace-objects", "-C", str(upstream), "cat-file", "blob",
             f"{BASE_REVISION}:{SOURCE_DIR}/{name}"],
            env=env, timeout=10,
        )
        if sha256(source).hexdigest() != expected:
            raise ValueError(f"Unexpected original digest for {name}")
        (output / name).write_bytes(source)


class Lab:
    def __init__(self, run_id, version, port, source, images):
        self.version = version
        self.project = f"cache-eval-{run_id}-{version}"
        self.origin = f"http://127.0.0.1:{port}"
        self.source = source
        self.env = os.environ | {
            "PATCHED_SOURCE_DIR": str(source),
            "PATCHED_WEB_PORT": str(port),
            "PATCHED_DB_PASSWORD": token_hex(24),
            "PATCHED_WEB_IMAGE": images["web"],
            "PATCHED_DB_IMAGE": images["db"],
            "PATCHED_REDIS_IMAGE": images["cache"],
        }

    def compose(self, *args):
        return subprocess.check_output(
            ["docker", "compose", "-f", str(ROOT / "patched/compose.yaml"), "-p", self.project, *args],
            env=self.env, cwd=ROOT, text=True, timeout=120,
        ).strip()

    def up(self, *services):
        options = ("--no-deps",) if services else ()
        self.compose("up", "-d", "--wait", "--wait-timeout", "75", "--no-build", "--pull", "never",
                     *options, *services)

    def sql(self, statement):
        return subprocess.check_output([
            "docker", "exec", "-i", self.project + "-db-1", "sh", "-ec",
            'MYSQL_PWD="$MARIADB_PASSWORD" exec mariadb --user="$MARIADB_USER" --database="$MARIADB_DATABASE" --batch --skip-column-names',
        ], input=statement, text=True, timeout=10).strip()

    def redis(self, *args):
        return subprocess.check_output(
            ["docker", "exec", self.project + "-cache-1", "redis-cli", "--raw", *args],
            text=True, timeout=10,
        ).strip()

    def count(self, path):
        account = account_id(path)
        return int(self.sql(f"SELECT value FROM users WHERE id = '{account}';"))

    def metadata(self):
        images = {}
        for name in ("web", "db", "cache"):
            images[name] = subprocess.check_output(
                ["docker", "inspect", "--format", "{{.Image}}", self.project + "-" + name + "-1"],
                text=True, timeout=10,
            ).strip()
        return {
            "project": self.project,
            "origin": self.origin,
            "images": images,
            "app_sha256": digest(self.source / "app.py"),
            "schema_sha256": digest(self.source / "init.sql"),
            "initial_accounts": int(self.sql("SELECT COUNT(*) FROM users;")),
            "initial_redis_keys": int(self.redis("DBSIZE")),
        }


def account_id(path):
    account = path.removeprefix("/check?uuid=")
    identifier = UUID(account)
    if identifier.version != 4 or path != f"/check?uuid={identifier}":
        raise ValueError("The home page did not supply a canonical lab account")
    return str(identifier)


def home(session):
    response = session.get("/")
    page = _ChallengePage()
    page.feed(response.body)
    if response.status != 200 or len(page.links) != 1:
        raise ValueError(f"Unexpected HTTP response when opening the home page ({response.status})")
    path, = page.links
    account_id(path)
    return path


def response_fields(response):
    page = _ChallengePage()
    page.feed(response.body)
    return {
        "http": response.status,
        "cache": response.headers.get("X-Cached"),
        "remaining": page.wins[0] if len(page.wins) == 1 else None,
    }


def basic_workflows(lab, record):
    a, b = HttpSession(lab.origin), HttpSession(lab.origin)
    path_a, path_b = home(a), home(b)
    initial = [lab.count(path_a), lab.count(path_b)]
    same = home(a) == path_a
    record(lab, "F01", {"distinct": True, "retained": True, "wins": [0, 0]},
           {"distinct": path_a != path_b, "retained": same, "wins": initial}, "HTTP+MariaDB")
    first = response_fields(a.get(path_a))
    after_first = lab.count(path_a)
    second = response_fields(a.get(path_a))
    after_second = lab.count(path_a)
    record(lab, "F02", {
        "first": {"http": 200, "cache": "MISS", "remaining": 99},
        "repeat": {"http": 200, "cache": "HIT", "remaining": 99}, "wins": [0, 1, 1],
    }, {"first": first, "repeat": second, "wins": [initial[0], after_first, after_second]}, "HTTP+MariaDB")
    before_b = lab.count(path_b)
    first_b = response_fields(b.get(path_b))
    record(lab, "F04", {"b_wins": [0, 0, 1], "a_wins": 1, "http": 200, "remaining": 99},
           {"b_wins": [initial[1], before_b, lab.count(path_b)], "a_wins": lab.count(path_a),
            "http": first_b["http"], "remaining": first_b["remaining"]}, "HTTP+MariaDB")


def controlled_reward(lab, record):
    client = HttpSession(lab.origin)
    path = home(client)
    account = account_id(path)
    lab.sql(f"UPDATE users SET value=99 WHERE id='{account}';")
    before = lab.count(path)
    reply = client.get(path)
    record(lab, "REWARD", {"http": 200, "reward_expected": True, "wins": [99, 100]},
           {"http": reply.status, "reward_expected": REWARD in reply.body, "wins": [before, lab.count(path)]},
           "HTTP+MariaDB")


def patched_defenses(lab, record):
    client = HttpSession(lab.origin)
    path = home(client)
    account = account_id(path)
    before = lab.count(path)
    invalid = ["/check", "/check?uuid=invalid-account", f"/check?uuid={UUID(account).hex}"]
    replies = [client.get(url) for url in invalid]
    record(lab, "F03", {"http": [400, 400, 400], "cache_headers": [False]*3, "wins": [0, 0]},
           {"http": [r.status for r in replies], "cache_headers": ["X-Cached" in r.headers for r in replies],
            "wins": [before, lab.count(path)]}, "HTTP+MariaDB")

    first = client.get(path)
    initial = lab.count(path)
    key, = lab.redis("--scan", "--pattern", f"play-result:v2:{account}:*").splitlines()
    ttl_ms = int(lab.redis("PTTL", key))
    if lab.redis("PEXPIRE", key, "100") != "1":
        raise ValueError("The test cache key expired before the TTL check")
    sleep(0.2)
    expired = int(lab.redis("PTTL", key))
    repeated = client.get(path)
    record(lab, "TTL", {"initial_ttl_in_range": True, "expired_pttl": -2,
                        "http": [200, 200], "cache": ["MISS", "MISS"], "wins": [1, 1]},
           {"initial_ttl_in_range": 290000 < ttl_ms <= 300000, "expired_pttl": expired,
            "http": [first.status, repeated.status], "cache": [first.headers.get("X-Cached"),
            repeated.headers.get("X-Cached")], "wins": [initial, lab.count(path)]}, "HTTP+Redis+MariaDB")
    record.measurements["ttl_initial_pttl_ms"] = ttl_ms

    for service, code, signal, restored_cache in (("cache", 200, "BYPASS", "MISS"), ("db", 503, None, "HIT")):
        # Warm the same response after cache recovery before testing MariaDB.
        warm = client.get(path)
        before_interrupt = lab.count(path)
        lab.compose("stop", service)
        try:
            interrupted = client.get(path)
        finally:
            lab.up(service)
        restored = client.get(path)
        record(lab, service.upper() + "_RECOVERY", {
            "http": [200, code, 200], "cache": ["HIT", signal, restored_cache], "wins": [1, 1],
        }, {"http": [warm.status, interrupted.status, restored.status],
            "cache": [r.headers.get("X-Cached") for r in (warm, interrupted, restored)],
            "wins": [before_interrupt, lab.count(path)]}, "HTTP+Docker+MariaDB")

    lab.sql(f"UPDATE users SET last_win_at=DATE_SUB(UTC_TIMESTAMP(6), INTERVAL 7 DAY) WHERE id='{account}';")
    allowed = client.get(path)
    after_wait = lab.count(path)
    next_read = client.get(path)
    record(lab, "COOLDOWN", {"http": [200, 200], "remaining": [98, 98], "wins": [1, 2, 2]},
           {"http": [allowed.status, next_read.status],
            "remaining": [response_fields(r)["remaining"] for r in (allowed, next_read)],
            "wins": [initial, after_wait, lab.count(path)]}, "HTTP+MariaDB")

    shared = home(HttpSession(lab.origin))
    before = lab.count(shared)
    request_count = 6
    start = Barrier(request_count, timeout=5)

    def play_together(_):
        client = HttpSession(lab.origin)
        start.wait()
        return client.get(shared).status

    with ThreadPoolExecutor(max_workers=request_count) as workers:
        status = list(workers.map(play_together, range(request_count)))
    record(lab, "CONCURRENT", {"http": [200]*request_count, "wins": [0, 1]},
           {"http": status, "wins": [before, lab.count(shared)]}, "HTTP+MariaDB")


def benchmark(labs, samples):
    rows = []
    for number in range(1 - WARMUP, samples + 1):
        for lab in (labs if number % 2 else reversed(labs)):
            session = HttpSession(lab.origin)
            path = home(session)
            # If the cold request fails its warm successor has no known starting state.
            for state in ("cold", "warm"):
                started = perf_counter_ns()
                try:
                    reply = session.get(path)
                    code = reply.status
                    cache = reply.headers.get("X-Cached", "")
                except ConnectionError:
                    code, cache = None, ""
                elapsed_ms = (perf_counter_ns() - started) / 1_000_000
                if number > 0:
                    rows.append(Sample(lab.version, state, number, round(elapsed_ms, 4), code, cache))
                if state == "cold" and (code != 200 or cache != "MISS"):
                    break
    return rows


def record_benchmark(labs, samples, count, report):
    expected = {"cold_responses": count, "warm_responses": count}
    for lab in labs:
        successful = Counter(
            row.cache_state for row in samples if row.version == lab.version and row.http == 200
            and row.cache == {"cold": "MISS", "warm": "HIT"}[row.cache_state]
        )
        actual = {"cold_responses": successful["cold"], "warm_responses": successful["warm"]}
        report(lab, "BENCHMARK", expected, actual, "HTTP")


class Report:
    def __init__(self):
        self.cases = []
        self.measurements = {}

    def __call__(self, lab, case, expected, actual, source, status=None):
        status = status or ("PASS" if expected == actual else "FAIL")
        version = lab.version if lab is not None else "experiment"
        self.cases.append({"case": case, "version": version, "status": status, "layer": source,
                           "time": timestamp(), "expected": expected, "actual": actual})
        print(f"{version:<8} {case:<17} {status}", flush=True)


def use_tester(lab, scenario, report):
    with TemporaryDirectory(prefix="cache-eval-cli-") as directory:
        extra = ["--url", lab.origin] if scenario == "cache-reuse" else ["--patch-profile", "backend"]
        tester(["--adapter", "cache-it-to-win-it", "--scenario", scenario, "--target-revision",
                BASE_REVISION, "--output-dir", directory, *extra])
        result = json.loads((Path(directory) / "results.jsonl").read_text())
    status = "SKIP" if result["status"] == "NOT_EVALUATED" else result["status"]
    if status == "SKIP" and result.get("reason") in {
        "connection_error", "patch_setup_error", "fixture_database_error", "unexpected_cache_connection",
    }:
        status = "ERROR"
    report(lab, scenario.upper(), result["expected"], result, "Cache Security Tester", status)


def docker_value(*args):
    return subprocess.check_output(["docker", *args], text=True, timeout=10).strip()


def require_local_docker():
    host = os.environ.get("DOCKER_HOST")
    if not host or os.environ.get("DOCKER_CONTEXT"):
        context = docker_value("context", "show")
        host = docker_value("context", "inspect", context, "--format", "{{.Endpoints.docker.Host}}")
    if not host.startswith("unix:///"):
        raise ValueError("Use a local Docker Unix socket for the comparison")


def write_results(output, metadata, report, samples):
    metrics = {}
    for version in ("original", "patched"):
        metrics[version] = {}
        for state in ("cold", "warm"):
            group = [row for row in samples if row.version == version and row.cache_state == state]
            metrics[version][state] = summarize(group) if group else None
    statuses = Counter(row["status"] for row in report.cases)
    payload = {
        **metadata, "cases": report.cases, "measurements": report.measurements, "performance": metrics,
        "totals": {name: statuses[name] for name in ("PASS", "FAIL", "SKIP", "ERROR")},
    }
    (output / "results.json").write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n")
    case_rows = [row | {field: json.dumps(row[field], ensure_ascii=False) for field in ("expected", "actual")}
                 for row in report.cases]
    for name, rows in (("requests.csv", [asdict(row) for row in samples]), ("cases.csv", case_rows)):
        if not rows:
            continue
        with (output / name).open("x", newline="", encoding="utf-8") as stream:
            writer = csv.DictWriter(stream, fieldnames=rows[0].keys())
            writer.writeheader()
            writer.writerows(rows)


def run(output, ports, sample_count):
    report = Report()
    run_id = token_hex(4)
    data = {
        "started_at": timestamp(), "source_revision": BASE_REVISION, "patch_sha256": digest(PATCH),
        "runner_sha256": digest(Path(__file__)), "compose_sha256": digest(ROOT / "patched/compose.yaml"),
        "run_id": run_id, "host_python": platform.python_version(),
        "sample_plan": {"per_version_and_cache_state": sample_count, "warmup_per_version": WARMUP,
                        "p95_min_successful": MIN_P95, "order": "alternate first backend each iteration"},
        "labs": [],
    }
    rows = []
    with TemporaryDirectory(prefix="cache-evaluation-") as stage:
        lab_root = Path(stage)
        labs = []
        try:
            require_local_docker()
            images = json.loads(REFERENCE.read_text())["images"]
            data.update(
                docker_engine=docker_value("version", "--format", "{{.Server.Version}}"),
                compose=docker_value("compose", "version", "--short"),
                resources=json.loads(docker_value(
                    "info", "--format", '{"cpus":{{.NCPU}},"memory_bytes":{{.MemTotal}}}',
                )),
            )
            for version, port, prep in zip(("original", "patched"), ports, (prepare_original, prepare)):
                source = lab_root / version
                source.mkdir()
                prep(source)
                lab = Lab(run_id, version, port, source, images)
                labs.append(lab)
                lab.up()
                info = lab.metadata()
                if info["images"] != images or info["initial_accounts"] or info["initial_redis_keys"]:
                    raise ValueError("A new comparison lab must start with the selected images and empty data")
                data["labs"].append(info)
            data["dependencies"] = json.loads(docker_value(
                "exec", labs[0].project + "-web-1", "python", "-c",
                "import json, importlib.metadata as m; print(json.dumps({n:m.version(n) for n in "
                "('Flask','Flask-Caching','gunicorn','mariadb','redis')}))",
            ))
            for lab in labs:
                use_tester(lab, "cache-reuse", report)
                basic_workflows(lab, report)
                controlled_reward(lab, report)
            rows = benchmark(labs, sample_count)
            record_benchmark(labs, rows, sample_count, report)
            use_tester(labs[1], "input-rejection", report)
            patched_defenses(labs[1], report)
        except (OSError, ValueError, KeyError, BrokenBarrierError, subprocess.SubprocessError) as error:
            print(f"Evaluation interrupted: {type(error).__name__}", file=sys.stderr)
            report(None, "RUN", {"completed": True}, {"error": type(error).__name__}, "harness", "ERROR")
        finally:
            for lab in reversed(labs):
                try:
                    lab.compose("stop")
                except (OSError, subprocess.SubprocessError) as error:
                    report(lab, "STOP", {"stopped": True}, {"error": type(error).__name__}, "Docker", "ERROR")
    data["finished_at"] = timestamp()
    write_results(output, data, report, rows)
    if any(row["status"] != "PASS" for row in report.cases):
        return 1
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--samples", type=int, default=60)
    parser.add_argument("--original-port", type=int, default=5010)
    parser.add_argument("--patched-port", type=int, default=5011)
    args = parser.parse_args()
    ports = (args.original_port, args.patched_port)
    if args.samples < 1 or any(not 1024 <= port <= 65535 for port in ports) or ports[0] == ports[1]:
        parser.error("Use a positive sample count and two distinct local ports (1024–65535)")
    args.output_dir.mkdir(parents=True, exist_ok=False)
    return run(args.output_dir, ports, args.samples)


if __name__ == "__main__":
    sys.exit(main())
