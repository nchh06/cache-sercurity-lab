import json

import pytest

from experiments import compare_backends
from experiments.compare_backends import Sample, summarize


def test_small_samples_preserve_error_rate_and_omit_p95():
    samples = [
        Sample("original", "cold", 1, 1.0, 200, "MISS"),
        Sample("original", "cold", 2, 2.0, 503, ""),
        Sample("original", "cold", 3, 3.0, 200, "MISS"),
        Sample("original", "cold", 4, 5000.0, None, ""),
    ]
    assert summarize(samples) == {
        "samples": 4, "errors": 2, "error_rate": 0.5, "hit": 0, "miss": 2,
        "successful_samples": 2, "mean_ms": 2.0, "median_ms": 2.0, "p95_ms": None,
    }


def test_p95_uses_nearest_rank_on_successful_requests():
    samples = [Sample("patched", "warm", i, float(i), 200, "HIT") for i in range(1, 61)]
    metrics = summarize(samples)
    assert metrics["p95_ms"] == 57.0
    assert metrics["mean_ms"] == metrics["median_ms"] == 30.5
    assert metrics["error_rate"] == 0.0
    assert metrics["hit"] == 60


def test_setup_error_before_first_lab_has_a_failed_exit_and_a_report(tmp_path, monkeypatch):
    def fake_docker(*args):
        return '{"cpus":4,"memory_bytes":8192}' if args[0] == "info" else "test-version"

    def unavailable_source(_directory):
        raise ValueError("Source unavailable")

    monkeypatch.setattr(compare_backends, "docker_value", fake_docker)
    monkeypatch.setenv("DOCKER_HOST", "unix:///var/run/docker.sock")
    monkeypatch.delenv("DOCKER_CONTEXT", raising=False)
    monkeypatch.setattr(compare_backends, "prepare_original", unavailable_source)

    assert compare_backends.run(tmp_path, (5010, 5011), 60) == 1
    report = json.loads((tmp_path / "results.json").read_text())
    assert report["totals"] == {"PASS": 0, "FAIL": 0, "SKIP": 0, "ERROR": 1}
    assert report["cases"][0]["case"] == "RUN"


def test_remote_docker_host_is_rejected(monkeypatch):
    monkeypatch.setenv("DOCKER_HOST", "tcp://192.0.2.10:2375")
    monkeypatch.delenv("DOCKER_CONTEXT", raising=False)
    with pytest.raises(ValueError, match="local Docker Unix socket"):
        compare_backends.require_local_docker()
