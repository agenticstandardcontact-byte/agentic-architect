#!/usr/bin/env python3
"""Inspect and reclaim Azure Static Web Apps preview environments.

Why this exists: the Free plan allows three preview environments at a time
(Azure quota table, https://learn.microsoft.com/en-us/azure/static-web-apps/quotas).
A preview's lifecycle is tied to its pull request, and the Close Pull Request Job
in .github/workflows/azure-static-web-apps-*.yml deletes it when the PR closes.
While that workflow is disabled a merged PR leaves its environment behind for
ever, and the next PR fails with "This Static Web App already has the maximum
number of staging environments".

Usage:
  python scripts/swa_previews.py status
  python scripts/swa_previews.py prune            # dry run: prints the plan
  python scripts/swa_previews.py prune --apply    # deletes STALE previews only
  python scripts/swa_previews.py selftest

An environment is matched to its pull request by its source branch, not by the
environment name: measured 2026-12-17, environment "88" belongs to PR #132.

A preview is STALE when its pull request is closed or merged. The production
environment ("default") is never a candidate, and a preview whose pull request
cannot be resolved is reported as "UNKNOWN - kept".
"""

import argparse
import json
import os
import shutil
import subprocess
import sys

REPO = "agenticstandardcontact-byte/agentic-architect"
RESOURCE_GROUP = os.environ.get("SWA_RESOURCE_GROUP", "rg-agentic-architect")
SITE = os.environ.get("SWA_SITE", "agentic-architect")
API_VERSION = "2022-09-01"
STALE = "STALE"
IN_USE = "in use"
PRODUCTION = "production"
UNKNOWN = "UNKNOWN - kept"


def run(argv):
    """Run a command, return (returncode, stdout, stderr) decoded as UTF-8."""
    exe = shutil.which(argv[0]) or argv[0]
    proc = subprocess.run([exe] + list(argv[1:]), capture_output=True)
    return (
        proc.returncode,
        proc.stdout.decode("utf-8", "replace"),
        proc.stderr.decode("utf-8", "replace"),
    )


def subscription_id():
    rc, out, err = run(["az", "account", "show", "--query", "id", "-o", "tsv"])
    if rc != 0:
        sys.exit("az account show failed: " + err.strip())
    return out.strip()


def builds_url(sub):
    return (
        "https://management.azure.com/subscriptions/%s/resourceGroups/%s"
        "/providers/Microsoft.Web/staticSites/%s/builds?api-version=%s"
        % (sub, RESOURCE_GROUP, SITE, API_VERSION)
    )


def list_builds(sub):
    rc, out, err = run(["az", "rest", "--method", "get", "--url", builds_url(sub)])
    if rc != 0:
        sys.exit("listing environments failed: " + err.strip())
    builds = []
    for item in json.loads(out).get("value", []):
        props = item.get("properties") or {}
        builds.append(
            {
                "name": (item.get("id") or "").rsplit("/", 1)[-1],
                "host": props.get("hostname") or "",
                "branch": props.get("sourceBranch") or "",
            }
        )
    return builds


def env_pr(branch):
    """Newest pull request whose head is branch, as (number, state)."""
    if not branch:
        return None, "unknown"
    rc, out, _err = run(
        [
            "gh",
            "pr",
            "list",
            "--repo",
            REPO,
            "--head",
            branch,
            "--state",
            "all",
            "--limit",
            "1",
            "--json",
            "number,state,mergedAt",
        ]
    )
    if rc != 0:
        return None, "unknown"
    items = json.loads(out or "[]")
    if not items:
        return None, "unknown"
    item = items[0]
    state = "merged" if item.get("mergedAt") else (item.get("state") or "unknown").lower()
    return item.get("number"), state


def classify(name, state):
    """Verdict for one environment, from its name and its pull request state."""
    state = (state or "").lower()
    if name == "default":
        return PRODUCTION
    if state in ("closed", "merged"):
        return STALE
    if state == "open":
        return IN_USE
    return UNKNOWN


def plan(builds, resolved):
    """Pair every environment with its verdict; production is never deletable."""
    rows = []
    for build in builds:
        number, state = resolved.get(build["name"], (None, "unknown"))
        rows.append(
            dict(
                build,
                pr=number,
                pr_state=state,
                verdict=classify(build["name"], state),
            )
        )
    return rows


def gather(sub):
    builds = list_builds(sub)
    resolved = {}
    for build in builds:
        if build["name"] == "default":
            continue
        resolved[build["name"]] = env_pr(build["branch"])
    return plan(builds, resolved)


def print_plan(rows):
    width = max([len(r["name"]) for r in rows] + [len("environment")])
    print(
        "%-*s  %-7s  %-7s  %-14s  %s"
        % (width, "environment", "pr", "pr", "verdict", "branch")
    )
    for row in rows:
        print(
            "%-*s  %-7s  %-7s  %-14s  %s"
            % (
                width,
                row["name"],
                "-" if row["pr"] is None else row["pr"],
                row["pr_state"],
                row["verdict"],
                row["branch"] or "-",
            )
        )
    stale = [r for r in rows if r["verdict"] == STALE]
    print("RESULT environments=%d stale=%d" % (len(rows), len(stale)))
    return stale


def cmd_status(_args):
    print_plan(gather(subscription_id()))
    return 0


def cmd_prune(args):
    sub = subscription_id()
    stale = print_plan(gather(sub))
    for row in stale:
        if not args.apply:
            print("WOULD DELETE environment=%s pr=%s" % (row["name"], row["pr"]))
            continue
        url = (
            "https://management.azure.com/subscriptions/%s/resourceGroups/%s"
            "/providers/Microsoft.Web/staticSites/%s/builds/%s?api-version=%s"
            % (sub, RESOURCE_GROUP, SITE, row["name"], API_VERSION)
        )
        rc, _out, err = run(["az", "rest", "--method", "delete", "--url", url])
        if rc == 0:
            print("DELETED environment=%s pr=%s" % (row["name"], row["pr"]))
        else:
            print(
                "DELETE FAILED environment=%s pr=%s rc=%d %s"
                % (row["name"], row["pr"], rc, err.strip())
            )
    if not args.apply and stale:
        print("dry run: re-run with --apply to delete the STALE environments above")
    return 0


def selftest():
    builds = [
        {"name": "default", "host": "prod", "branch": "main"},
        {"name": "88", "host": "a", "branch": "fix/132-mailerlite-nine-rules"},
        {"name": "138", "host": "b", "branch": "fix/44-lab-pin"},
        {"name": "7", "host": "c", "branch": "gone-no-pr"},
    ]
    resolved = {"88": (132, "merged"), "138": (138, "open")}
    rows = plan(builds, resolved)
    verdicts = [r["verdict"] for r in rows]
    assert verdicts == [PRODUCTION, STALE, IN_USE, UNKNOWN], verdicts
    assert rows[1]["pr"] == 132, rows[1]
    assert [r["name"] for r in rows if r["verdict"] == STALE] == ["88"]
    assert classify("9", "closed") == STALE
    assert classify("9", "unknown") == UNKNOWN
    assert classify("default", "merged") == PRODUCTION
    print(
        "selftest OK: production never stale, merged and closed stale, "
        "open in use, unresolved kept"
    )
    return 0


def main(argv):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    command = parser.add_subparsers(dest="command", required=True)
    command.add_parser("status", help="list preview environments and their verdicts")
    prune = command.add_parser("prune", help="delete previews whose pull request is closed or merged")
    prune.add_argument("--apply", action="store_true", help="really delete (default is a dry run)")
    command.add_parser("selftest", help="check the verdict rules without touching Azure")
    args = parser.parse_args(argv)
    if args.command == "status":
        return cmd_status(args)
    if args.command == "prune":
        return cmd_prune(args)
    return selftest()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
