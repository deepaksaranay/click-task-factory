"""Tiny pytest plugin: writes {nodeid: outcome} to $HARBOR_REPORT."""

import json
import os

_results = {}


def pytest_runtest_logreport(report):
    current = _results.get(report.nodeid)
    if report.failed:
        _results[report.nodeid] = "failed"
    elif report.skipped and current is None:
        _results[report.nodeid] = "skipped"
    elif report.when == "call" and report.passed and current is None:
        _results[report.nodeid] = "passed"


def pytest_collectreport(report):
    if report.failed:
        _results[f"collect::{report.nodeid}"] = "error"


def pytest_sessionfinish(session, exitstatus):
    path = os.environ.get("HARBOR_REPORT")
    if path:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(_results, f, indent=0, sort_keys=True)
