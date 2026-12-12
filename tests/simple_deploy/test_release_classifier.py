"""Synthetic Git graphs; no private data, network, or deployment."""
import os
import subprocess
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

from scripts.release_classifier import (
    AUTO_DEPLOY_SAFE, DB_HOST_APPLY_REQUIRED, MANUAL_ROLLOUT_REQUIRED, NO_DEPLOY,
    DeployedReceipt, Identity, ReviewedPolicy, classify,
)


class ReleaseClassifierTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.name", "Synthetic")
        self.git("config", "user.email", "synthetic@example.invalid")
        self.git("config", "commit.gpgsign", "false")
        self.baseline = self.commit("app.py", "initial")
        self.policy = ReviewedPolicy("example/service", "test-target", ("app.py",), ("README.md",))
        self.base_id = self.identity(self.baseline, "a")

    def git(self, *args):
        return subprocess.check_output(["git", "-C", str(self.root), *args],
                                       stderr=subprocess.DEVNULL).decode().strip()

    def commit(self, path, value):
        file = self.root / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(value)
        self.git("add", "--", path)
        self.git("commit", "-qm", "synthetic")
        return self.git("rev-parse", "HEAD")

    def identity(self, sha, byte):
        return Identity("example/service", "test-target", sha, "sha256:" + byte * 64)

    def decision(self, **overrides):
        candidate = self.identity(self.git("rev-parse", "HEAD"), "b")
        args = dict(receipt=DeployedReceipt(self.base_id, "SUCCEEDED"),
                    expected_baseline=self.base_id, candidate=candidate,
                    expected_candidate=candidate, policy=self.policy,
                    expected_policy_digest=self.policy.digest())
        args.update(overrides)
        return classify(self.root, **args).classification

    def test_ordinary(self):
        self.commit("app.py", "ordinary")
        self.assertEqual(self.decision(), AUTO_DEPLOY_SAFE)

    def test_docs_only(self):
        self.commit("README.md", "docs")
        self.assertEqual(self.decision(), NO_DEPLOY)

    def test_multiple_merges(self):
        for i in range(2):
            branch = "work-" + str(i)
            self.git("switch", "-qc", branch)
            self.commit("app.py", str(i))
            self.git("switch", "-q", "main")
            self.git("merge", "--no-ff", "-qm", "merge", branch)
        self.assertEqual(self.decision(), AUTO_DEPLOY_SAFE)

    def test_reverted_sensitive_merge(self):
        self.git("switch", "-qc", "work")
        sensitive = self.commit("deploy/config.yml", "sensitive")
        self.git("revert", "--no-edit", sensitive)
        self.git("switch", "-q", "main")
        self.git("merge", "--no-ff", "-qm", "merge", "work")
        self.commit("app.py", "ordinary")
        self.assertEqual(self.decision(), MANUAL_ROLLOUT_REQUIRED)

    def test_db(self):
        self.commit("schema.sql", "synthetic")
        self.assertEqual(self.decision(), DB_HOST_APPLY_REQUIRED)

    def test_rename_checks_both_paths(self):
        self.git("mv", "app.py", "unknown.py")
        self.git("commit", "-qm", "rename")
        self.assertEqual(self.decision(), MANUAL_ROLLOUT_REQUIRED)

    def test_unknown(self):
        self.commit("unexpected.py", "unknown")
        self.assertEqual(self.decision(), MANUAL_ROLLOUT_REQUIRED)

    def test_nonancestor(self):
        self.git("switch", "-qc", "other")
        other = self.commit("app.py", "other")
        self.git("switch", "-q", "main")
        self.commit("README.md", "main")
        receipt = self.identity(other, "a")
        self.assertEqual(self.decision(receipt=DeployedReceipt(receipt, "SUCCEEDED"),
                                      expected_baseline=receipt), MANUAL_ROLLOUT_REQUIRED)

    def test_shallow(self):
        self.commit("app.py", "ordinary")
        (self.root / ".git/shallow").write_text(self.git("rev-parse", "HEAD") + "\n")
        self.assertEqual(self.decision(), MANUAL_ROLLOUT_REQUIRED)

    def test_missing_tree(self):
        self.commit("app.py", "ordinary")
        tree = self.git("rev-parse", "HEAD^{tree}")
        (self.root / ".git/objects" / tree[:2] / tree[2:]).unlink()
        self.assertEqual(self.decision(), MANUAL_ROLLOUT_REQUIRED)

    def test_identity_mismatches(self):
        self.commit("app.py", "ordinary")
        for overrides in (
            dict(receipt=DeployedReceipt(replace(self.base_id, digest="sha256:" + "c"*64), "SUCCEEDED")),
            dict(receipt=DeployedReceipt(self.base_id, "FAILED")),
            dict(expected_candidate=replace(self.identity(self.git("rev-parse", "HEAD"), "b"), target="other")),
            dict(expected_policy_digest="sha256:" + "c"*64),
            dict(policy=replace(self.policy, ordinary_paths=("unexpected.py",))),
        ):
            with self.subTest(overrides=overrides):
                self.assertEqual(self.decision(**overrides), MANUAL_ROLLOUT_REQUIRED)

    def test_ambiguous_path(self):
        self.commit("bad\nname.py", "synthetic")
        self.assertEqual(self.decision(), MANUAL_ROLLOUT_REQUIRED)

    def test_sensitive_not_overridable(self):
        self.commit("deploy.yml", "synthetic")
        policy = replace(self.policy, ordinary_paths=("deploy.yml",))
        self.assertEqual(self.decision(policy=policy, expected_policy_digest=policy.digest()),
                         MANUAL_ROLLOUT_REQUIRED)

    def test_symlink_not_ordinary(self):
        (self.root / "app.py").unlink()
        os.symlink("README.md", self.root / "app.py")
        self.git("add", "app.py")
        self.git("commit", "-qm", "symlink")
        self.assertEqual(self.decision(), MANUAL_ROLLOUT_REQUIRED)
