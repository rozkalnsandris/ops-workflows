"""Offline-testable private candidate identity and audit verification."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path


def check(condition, message):
    if not condition:
        raise ValueError(message)


def package_identity(repository, value):
    owner, name = repository.lower().split("/")
    check(isinstance(value, dict), "package response is not an object")
    check(value.get("visibility") == "private", "package must be private")
    check(value.get("name") == name and value.get("package_type") == "container",
          "package identity mismatch")
    account = value.get("owner")
    check(isinstance(account, dict) and isinstance(account.get("login"), str)
          and account["login"].lower() == owner, "package owner mismatch")
    package_id = value.get("id")
    check(type(package_id) is int and package_id > 0, "package id missing")
    return package_id


def bootstrap_plan(repository, image, requested, profile, event, attempt, run_id, ref,
                   repository_metadata, package_probe):
    """Owner-verified absence is a separate prerequisite; 404 alone proves nothing."""
    check(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9-]*/[A-Za-z0-9][A-Za-z0-9._-]*", repository)
          is not None, "invalid repository")
    check(image == "ghcr.io/" + repository.lower() and requested == image,
          "bootstrap image binding mismatch")
    check(profile == "private-read-only" and event == "workflow_dispatch"
          and attempt == "1" and re.fullmatch(r"[1-9][0-9]*", run_id) is not None,
          "bootstrap requires first explicit manual dispatch")
    check(isinstance(repository_metadata, dict)
          and repository_metadata.get("full_name") == repository
          and repository_metadata.get("private") is True
          and repository_metadata.get("visibility") == "private"
          and isinstance(repository_metadata.get("default_branch"), str)
          and bool(repository_metadata["default_branch"])
          and ref == "refs/heads/" + repository_metadata["default_branch"],
          "fresh private repository identity not verified")
    lines = package_probe.splitlines()
    check(bool(lines) and re.fullmatch(r"HTTP/(?:1\.[01]|2(?:\.0)?) 404(?: [^\r\n]*)?", lines[0])
          is not None, "bootstrap package probe is not an explicit 404")
    return "bootstrap-" + run_id


def pushed_digest(tag, output):
    check(re.fullmatch(r"[a-f0-9]{40}", tag) is not None, "invalid source tag")
    return _tag_digest(tag, output)


def bootstrap_digest(tag, output):
    check(re.fullmatch(r"bootstrap-[1-9][0-9]*", tag) is not None, "invalid bootstrap tag")
    return _tag_digest(tag, output)


def _tag_digest(tag, output):
    matches = re.findall(r"^" + re.escape(tag) + r": digest: (sha256:[a-f0-9]{64}) size: [0-9]+[ \t]*$",
                         output, flags=re.MULTILINE)
    check(len(matches) == 1, "push digest missing or ambiguous")
    return matches[0]


def verify_audits(image, apk, py, root, exact):
    check(re.fullmatch(r"sha256:[a-f0-9]{64}", image) is not None, "invalid image id")
    check(bool(apk) and bool(py), "actual inventory missing")
    check(exact["Metadata"]["ImageID"] == image
          and exact["Metadata"]["ImageConfig"]["architecture"] == "arm64", "audited image mismatch")
    for report in (root, exact):
        check(report["Metadata"]["OS"]["Family"] == "alpine", "unexpected OS")
        results = report["Results"]
        scanned_apk = {p["Name"]: p["Version"] for r in results
                       if r["Class"] == "os-pkgs" for p in r.get("Packages", [])}
        scanned_py = {p["Name"].lower(): p["Version"] for r in results
                      if r["Class"] == "lang-pkgs" and r["Type"] == "python-pkg"
                      for p in r.get("Packages", [])}
        check(scanned_apk == apk and scanned_py == py, "audit inventory mismatch")
        for result in results:
            for finding in result.get("Vulnerabilities") or []:
                check(finding.get("Severity") in {"LOW", "MEDIUM"}, "blocking vulnerability")


def read_apk(path):
    apk = {}
    for record in Path(path).read_text().split("\n\n"):
        fields = {line[:1]: line[2:] for line in record.splitlines() if line[1:2] == ":"}
        if "P" in fields and "V" in fields:
            apk[fields["P"]] = fields["V"]
    return apk


def main(args):
    command, *params = args
    if command == "package":
        repo, path = params
        print(package_identity(repo, json.loads(Path(path).read_text())))
    elif command == "bootstrap-plan":
        repo, image, requested, profile, event, attempt, run_id, ref, repo_path, probe_path = params
        print(bootstrap_plan(repo, image, requested, profile, event, attempt, run_id, ref,
                             json.loads(Path(repo_path).read_text()), Path(probe_path).read_text()))
    elif command == "bootstrap-digest":
        tag, path = params
        print(bootstrap_digest(tag, Path(path).read_text()))
    elif command == "digest":
        tag, path = params
        print(pushed_digest(tag, Path(path).read_text()))
    elif command == "audit":
        image, apk, py, root, exact = params
        verify_audits(image, read_apk(apk), json.loads(Path(py).read_text()),
                      json.loads(Path(root).read_text()), json.loads(Path(exact).read_text()))
        print("Exact private image and rootfs inventory audits PASS")
    else:
        raise ValueError("unknown verification operation")


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except (ValueError, KeyError, TypeError, OSError, AttributeError):
        sys.exit("PRIVATE_CANDIDATE_VERIFICATION_FAILED")
