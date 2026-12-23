from __future__ import annotations

import copy
import json
import re
import tempfile
import unittest
from pathlib import Path

from scripts.validate_simple_deploy import (ValidationError, validate_manifest,
                                            validate_publication_profile, validate_root)

from scripts.private_candidate import (bootstrap_digest, bootstrap_plan, package_identity,
                                       pushed_digest, verify_audits)
from tests.simple_deploy.test_release_classifier import ReleaseClassifierTests  # noqa: F401; shared CI discovery

ROOT = Path(__file__).resolve().parents[2]


def valid_manifest() -> dict:
    return {
        "schema": "rozkalns.simple-deploy.consumer.v1",
        "repository": "rozkalnsandris/example-service",
        "image": "ghcr.io/rozkalnsandris/example-service",
        "build": {
            "context": ".",
            "dockerfile": "Dockerfile",
            "architecture": "linux/arm64",
        },
        "target": {
            "alias": "example-service-rpi5",
            "runtime_class": "rpi5-compose",
        },
        "compose": {
            "project": "example-service",
            "file": "deploy/docker-compose.production.yml",
            "service": "web",
        },
        "health": {
            "liveness_path": "/health",
            "readiness": {"state": "required", "path": "/ready"},
        },
        "persistence": {"volumes": ["example_data"]},
        "registry": {"pull_profile": "public-anonymous-pull"},
        "forbidden_operations": [
            "database-schema-data-mutation",
            "destructive-recovery",
            "secrets-credentials-permissions",
            "cloudflare-dns-network",
            "private-provider-activation",
            "unrelated-host-control",
        ],
    }


class SimpleDeployContractTests(unittest.TestCase):
    def test_repository_contract_passes(self) -> None:
        validate_root(ROOT)

    def test_valid_consumer_manifest_is_caller_bound(self) -> None:
        result = validate_manifest(valid_manifest(), "rozkalnsandris/example-service")
        self.assertEqual(result["image"], "ghcr.io/rozkalnsandris/example-service")
        self.assertEqual(result["target_alias"], "example-service-rpi5")
        self.assertRegex(result["manifest_sha256"], r"^[0-9a-f]{64}$")

    def test_public_publication_remains_eligible(self) -> None:
        validate_publication_profile(validate_manifest(valid_manifest()), "false")

    def test_private_repository_cannot_use_public_profile(self) -> None:
        with self.assertRaisesRegex(ValidationError, "requires private-read-only"):
            validate_publication_profile(validate_manifest(valid_manifest()), "true")

    def test_private_profile_only_eligible_in_private_repository(self) -> None:
        manifest = valid_manifest()
        manifest["registry"]["pull_profile"] = "private-read-only"
        outputs = validate_manifest(manifest)
        validate_publication_profile(outputs, "true")
        with self.assertRaisesRegex(ValidationError, "requires public-anonymous-pull"):
            validate_publication_profile(outputs, "false")

    def test_missing_or_unrecognized_visibility_fails_closed(self) -> None:
        for visibility in ("", "null", "unknown", "True"):
            with self.subTest(visibility=visibility):
                with self.assertRaisesRegex(ValidationError, "visibility is unknown"):
                    validate_publication_profile(validate_manifest(valid_manifest()), visibility)

    def test_private_package_identity(self) -> None:
        value = {"id": 8, "name": "example-service", "package_type": "container",
                 "visibility": "private", "owner": {"login": "rozkalnsandris"}}
        self.assertEqual(package_identity("rozkalnsandris/example-service", value), 8)
        for key, bad in (("id", True), ("visibility", "public"), ("visibility", "internal"),
                         ("name", "other"), ("package_type", "npm"), ("owner", {"login": "other"})):
            with self.subTest(key=key):
                with self.assertRaises(ValueError):
                    package_identity("rozkalnsandris/example-service", dict(value, **{key: bad}))
        with self.assertRaises(ValueError):
            package_identity("rozkalnsandris/example-service", {})

    def test_private_push_digest_is_exact_and_unambiguous(self) -> None:
        tag = "a" * 40
        digest = "sha256:" + "b" * 64
        line = f"{tag}: digest: {digest} size: 123"
        self.assertEqual(pushed_digest(tag, line), digest)
        for bad in ("", line + "\n" + line, line.replace(tag, "latest"), line.replace(digest, "unknown")):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    pushed_digest(tag, bad)

    def test_private_audit_rejects_inventory_and_image_drift(self) -> None:
        image = "sha256:" + "a" * 64
        apk = {"busybox": "1"}
        py = {"example": "2"}
        root = {"Metadata": {"OS": {"Family": "alpine"}}, "Results": [
            {"Class": "os-pkgs", "Packages": [{"Name": "busybox", "Version": "1"}]},
            {"Class": "lang-pkgs", "Type": "python-pkg", "Packages": [{"Name": "example", "Version": "2"}]},
        ]}
        exact = copy.deepcopy(root)
        exact["Metadata"].update(ImageID=image, ImageConfig={"architecture": "arm64"})
        verify_audits(image, apk, py, root, exact)
        for bad in ("identity", "inventory", "high", "unknown", "missing"):
            with self.subTest(bad=bad):
                changed = copy.deepcopy(exact)
                if bad == "identity":
                    changed["Metadata"]["ImageID"] = "sha256:" + "b" * 64
                elif bad == "inventory":
                    changed["Results"][0]["Packages"][0]["Version"] = "2"
                elif bad == "missing":
                    changed["Results"] = []
                else:
                    changed["Results"][0]["Vulnerabilities"] = [{"Severity": "HIGH" if bad == "high" else "UNKNOWN"}]
                with self.assertRaises(ValueError):
                    verify_audits(image, apk, py, root, changed)

    def test_private_workflow_audits_before_publication_and_blocks_promotion(self) -> None:
        workflow = (ROOT / ".github" / "workflows" / "simple-deploy.yml").read_text(encoding="utf-8")
        self.assertLess(workflow.index("Verify exact private candidate and both audit inventories"),
                        workflow.index("Prove existing private package and publish audited candidate"))
        private = workflow.split("Prove existing private package and publish audited candidate", 1)[1]
        self.assertLess(private.index("package_id=$(python3"), private.index("docker push"))
        self.assertIn("Advance production discovery pointer to exact digest\n        if: needs.validate.outputs.pull_profile == 'public-anonymous-pull'", workflow)
        self.assertIn('pointer = "" if private else', workflow)

    def test_bootstrap_manual_exact_private_gate(self) -> None:
        repo = "rozkalnsandris/example-service"
        image = "ghcr.io/" + repo
        metadata = dict(full_name=repo, private=True, visibility="private", default_branch="main")
        args = [repo, image, image, "private-read-only", "workflow_dispatch", "1",
                "12345", "refs/heads/main", metadata, "HTTP/2.0 404 Not Found\n"]
        self.assertEqual(bootstrap_plan(*args), "bootstrap-12345")
        for index, value in ((1, "ghcr.io/other/example-service"), (2, ""), (3, "public-anonymous-pull"),
                             (4, "push"), (5, "2"), (6, "0"), (7, "refs/heads/other"),
                             (8, dict(metadata, private=False)), (8, dict(metadata, visibility="public")),
                             (8, dict(metadata, full_name="other/example-service")),
                             (9, ""), (9, "HTTP/2.0 200 OK"), (9, "HTTP/2.0 403 Forbidden"),
                             (9, "HTTP/2.0 429 Too Many Requests"), (9, "HTTP/2.0 500 Error")):
            with self.subTest(index=index, value=value):
                changed = args.copy()
                changed[index] = value
                with self.assertRaises(ValueError):
                    bootstrap_plan(*changed)

    def test_bootstrap_digest_is_not_application_or_production_tag(self) -> None:
        tag = "bootstrap-12345"
        digest = "sha256:" + "b" * 64
        line = f"{tag}: digest: {digest} size: 123"
        self.assertEqual(bootstrap_digest(tag, line), digest)
        for bad in ("latest", "production", "a" * 40, "bootstrap-0"):
            with self.assertRaises(ValueError):
                bootstrap_digest(bad, line)
        with self.assertRaises(ValueError):
            bootstrap_digest(tag, line + "\n" + line)
        with self.assertRaises(ValueError):
            pushed_digest(tag, line)

    def test_bootstrap_is_separate_and_has_no_application_context_or_intent(self) -> None:
        workflow = (ROOT / ".github" / "workflows" / "simple-deploy.yml").read_text(encoding="utf-8")
        self.assertIn("private_bootstrap_image:\n", workflow)
        self.assertIn("default: ''", workflow)
        self.assertIn("publish:\n    if: inputs.private_bootstrap_image == ''", workflow)
        bootstrap = workflow.split("\n  bootstrap:\n", 1)[1]
        self.assertIn("if: inputs.private_bootstrap_image != ''", bootstrap)
        self.assertIn("group: simple-deploy-", bootstrap)
        self.assertLess(bootstrap.index("bootstrap-plan"), bootstrap.index("docker push"))
        self.assertIn("FROM scratch", bootstrap)
        self.assertIn("USER 65534:65534", bootstrap)
        self.assertIn('--tag "$IMAGE:$tag" -', bootstrap)
        self.assertNotIn("BUILD_CONTEXT", bootstrap)
        self.assertNotIn("org.opencontainers.image.revision", bootstrap)
        self.assertNotIn("COPY ", bootstrap)
        self.assertNotIn("ENTRYPOINT", bootstrap)
        self.assertNotIn("CMD ", bootstrap)
        self.assertNotIn("outputs:", bootstrap)
        self.assertNotIn("GITHUB_OUTPUT", bootstrap)
        self.assertNotIn(":production", bootstrap)
        self.assertLess(bootstrap.index("docker push"), bootstrap.index('package_id=$(python3'))
        self.assertIn('test "$(docker image inspect "$IMAGE@$digest"', bootstrap)

    def test_unknown_command_field_fails_closed(self) -> None:
        manifest = valid_manifest()
        manifest["command"] = "docker compose up"
        with self.assertRaisesRegex(ValidationError, "forbidden/unknown"):
            validate_manifest(manifest)

    def test_unknown_secret_field_fails_closed(self) -> None:
        manifest = valid_manifest()
        manifest["registry"]["token"] = "secret"
        with self.assertRaisesRegex(ValidationError, "forbidden/unknown"):
            validate_manifest(manifest)

    def test_arbitrary_path_traversal_fails_closed(self) -> None:
        manifest = valid_manifest()
        manifest["build"]["context"] = "../outside"
        with self.assertRaisesRegex(ValidationError, "dot traversal"):
            validate_manifest(manifest)

    def test_image_must_match_caller_repository(self) -> None:
        manifest = valid_manifest()
        manifest["image"] = "ghcr.io/rozkalnsandris/other-service"
        with self.assertRaisesRegex(ValidationError, "caller-bound GHCR identity"):
            validate_manifest(manifest)

    def test_repository_must_match_caller(self) -> None:
        with self.assertRaisesRegex(ValidationError, "caller repository"):
            validate_manifest(valid_manifest(), "rozkalnsandris/other-service")

    def test_architecture_is_arm64_only_in_v1(self) -> None:
        manifest = valid_manifest()
        manifest["build"]["architecture"] = "linux/amd64"
        with self.assertRaisesRegex(ValidationError, "linux/arm64"):
            validate_manifest(manifest)

    def test_readiness_not_applicable_is_explicit(self) -> None:
        manifest = valid_manifest()
        manifest["health"]["readiness"] = {"state": "not-applicable"}
        result = validate_manifest(manifest)
        self.assertEqual(result["readiness_state"], "not-applicable")
        self.assertEqual(result["readiness_path"], "")

    def test_readiness_not_applicable_rejects_fake_path(self) -> None:
        manifest = valid_manifest()
        manifest["health"]["readiness"] = {"state": "not-applicable", "path": "/ready"}
        with self.assertRaisesRegex(ValidationError, "forbidden/unknown"):
            validate_manifest(manifest)

    def test_persistence_identity_is_explicit_even_when_empty(self) -> None:
        manifest = valid_manifest()
        manifest["persistence"] = {"volumes": []}
        result = validate_manifest(manifest)
        self.assertEqual(result["persistence_json"], "[]")

    def test_missing_sensitive_exclusion_fails_closed(self) -> None:
        manifest = valid_manifest()
        manifest["forbidden_operations"].remove("database-schema-data-mutation")
        with self.assertRaisesRegex(ValidationError, "complete fixed v1"):
            validate_manifest(manifest)

    def test_duplicate_persistence_volume_fails_closed(self) -> None:
        manifest = valid_manifest()
        manifest["persistence"]["volumes"] = ["example_data", "example_data"]
        with self.assertRaisesRegex(ValidationError, "duplicates"):
            validate_manifest(manifest)

    def test_manifest_digest_is_order_independent(self) -> None:
        first = validate_manifest(valid_manifest())["manifest_sha256"]
        reordered = json.loads(json.dumps(valid_manifest(), sort_keys=True))
        second = validate_manifest(reordered)["manifest_sha256"]
        self.assertEqual(first, second)

    def test_github_output_is_public_safe_single_line(self) -> None:
        manifest = valid_manifest()
        manifest["target"]["alias"] = "bad\noutput"
        with self.assertRaises(ValidationError):
            validate_manifest(manifest)

    def test_bootstrap_manifest_matches_consumer_contract(self) -> None:
        path = ROOT / "templates" / "simple-deploy" / ".simple-deploy.json"
        manifest = json.loads(path.read_text(encoding="utf-8"))
        result = validate_manifest(manifest, "rozkalnsandris/example-service")
        self.assertEqual(result["image"], "ghcr.io/rozkalnsandris/example-service")
        self.assertEqual(result["target_alias"], "example-service-rpi5")

    def test_bootstrap_caller_uses_immutable_shared_pin(self) -> None:
        path = ROOT / "templates" / "simple-deploy" / ".github" / "workflows" / "simple-deploy.yml"
        caller = path.read_text(encoding="utf-8")
        self.assertNotIn("@main", caller)
        self.assertNotIn("@v1", caller)
        self.assertRegex(
            caller,
            r"uses:\s*rozkalnsandris/ops-workflows/\.github/workflows/simple-deploy\.yml@[0-9a-f]{40}\s+#\s+v\d+\.\d+\.\d+",
        )
        self.assertIn("source_sha: ${{ github.sha }}", caller)
        self.assertIn("contents: read", caller)
        self.assertIn("packages: write", caller)

    def test_shared_build_uses_non_authoritative_inline_registry_cache(self) -> None:
        workflow = (ROOT / ".github" / "workflows" / "simple-deploy.yml").read_text(encoding="utf-8")
        self.assertIn('--cache-from "type=registry,ref=${IMAGE}:production"', workflow)
        self.assertIn('--cache-to "type=inline"', workflow)
        self.assertIn('--tag "${IMAGE}:${SOURCE_SHA}"', workflow)
        self.assertIn('"${IMAGE}@${DIGEST}"', workflow)

    def test_policy_forbids_runtime_credentials_and_sensitive_mutation(self) -> None:
        policy = json.loads((ROOT / "policy" / "simple-deploy-v1.json").read_text(encoding="utf-8"))
        self.assertFalse(policy["registry"]["workflow_accepts_runtime_registry_credentials"])
        self.assertFalse(policy["boundaries"]["ops_workflows_executes_rpi5_mutation"])
        self.assertFalse(policy["boundaries"]["ordinary_deploy_includes_database_or_data_mutation"])
        self.assertFalse(policy["boundaries"]["ordinary_deploy_includes_network_or_cloudflare_mutation"])
        self.assertTrue(policy["compatibility"]["simple_live_remains_for_sensitive_or_exceptional_operations"])
        self.assertTrue(policy["compatibility"]["queue_vnext_blocked_until_fleet_stable"])


if __name__ == "__main__":
    unittest.main()
