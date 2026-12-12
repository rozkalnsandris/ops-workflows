# SIMPLE-DEPLOY PRIVATE v1 — extension design

**Status: private candidate publication source; canary and runtime integration pending. Production promotion is disabled for private candidates.** Reuse the existing shared workflow, immutable registry digest, static host allowlist and per-target reconciler. Do not introduce a second deploy engine or change the proven public consumer path.

## Normal operating contract

After one-time reviewed private target activation, one ordinary eligible merge is sufficient: exact merged default-branch SHA -> GitHub-hosted ARM64 build -> automated synthetic tests and required exact-image audits -> private GHCR exact SHA/digest -> validated production pointer -> existing outbound pull reconciler -> exact running image/source and health receipt. No per-release owner command for the fixed ordinary operation. A failed gate does not promote or deploy; a failed deployment latches STOP and preserves evidence. Sensitive operations and unknown baseline-to-target classification stay manual. No retry/rollback/cleanup unless separately predeclared and approved.

## Shared GitHub-side work

- Bind private callers to repository event visibility and existing private-read-only profile. The private lane builds and audits locally on a hosted ARM64 runner before registry login. It requires fresh private repository status and an existing private container package with matching owner, name, type and positive package ID. It publishes only the exact SHA tag, pulls its digest back, and checks the audited config and package ID again. Missing package is not permission to create one.
- Implement reviewed private package identity and **visibility proof before any push of private source**, including first publication and existing-name collision. Repository privacy does not establish package privacy. Do not change visibility or create/modify access policy automatically. Verify documented API support with synthetic tests and a separately authorized private canary; missing/403/404/ambiguous evidence fails closed. Never fall back to a public package. No private source, identity, registry credentials or private runtime evidence in public shared repository/CI logs/issues.
- Use caller GITHUB_TOKEN with contents:read and packages:write only on hosted runner. Build once; test and audit the exact candidate before promotion; exact digest and source label must survive transport. Initial fixed profile: self-contained Python/Alpine ARM64 Dockerfile with pinned default base, nonroot 65534:65534, embedded synthetic unittest suite, default-disabled entrypoint and matching image/rootfs inventories. Consumer-specific test-count and dependency pin requirements stay in its CI. Other application classes need reviewed profiles; no arbitrary host commands or secrets passed through manifests. Keep the existing public workflow unchanged for existing pinned public consumers. Reuse shared concurrency/promotion/receipt logic, not copy it into consumers.
- Classification must consider the complete proven production baseline to candidate; unknown, schema-changing, credential, trust/network or destructive work is not ordinary. Make deployment success mean host receipt, not just registry promotion or HTTP 200.

## Trusted runtime work (separate source lane)

Extend the existing RPi5_main executor, not a persistent privileged runner, webhook, or generic SSH service. Static target registry binds one private image to one fixed Compose identity and persistence configuration. Select an isolated host-owned, target-bound read-only credential profile; never read token values into chat or public logs. Public anonymous profile stays isolated. No credentials in Compose, manifest, workflow inputs, repo, receipt or command-line arguments. Missing/expired/denied credentials fail closed without anonymous or broader-token fallback. Preserve digest freeze, target lock, failure latch and exact identity/health receipt.

GitHub documents classic PAT `read:packages` for external registry pulls, with account/package read access; GITHUB_TOKEN remains the Actions publisher, not a long-lived host token. The narrowly scoped exception in `policy/auto-live-v1.json` permits source design for a dedicated package-reader classic PAT with exactly `read:packages` on the trusted RPi5 `private-read-only` profile. The general PAT classic prohibition remains in force. Do not assume GitHub App or fine-grained PAT supports GHCR Docker pulls without proof. See https://docs.github.com/en/packages/learn-github-packages/about-permissions-for-github-packages.

Token scope alone is not package isolation: activation must prove the dedicated account's package read access is limited to the intended reviewed target, including inherited access. Require finite expiry, owner-controlled rotation/revocation and an isolated protected host credential profile. No `repo`, write/delete scopes, general GitHub API use, public fallback, secret exposure or passing credentials through workflows/manifests. If narrow account access cannot be established, stop before activation. Credential creation, storage, permissions, installation and standing activation remain separate exact owner decisions; this source exception grants none of them.

For Unix-socket-only applications, extend fixed health verification to the reviewed local socket without adding published ports or bypassing application authentication. Preserve exact existing trust boundary and persistence mounts. No automatic schema migration; one-time schema or runtime layout changes remain separately gated. A blocked or unresolved prior LIVE operation is not resolved, replayed or authorized by this design or a future source merge.

## Acceptance and rollout

1. Shared source contract + offline regression tests; preserve public compatibility. Implement real private publication admission and exact-image gates with simulated negative cases.
2. Trusted executor source + offline private-auth/target/health contract tests, including wrong target, denied/expired auth, public fallback, stale digest, persistence mismatch and receipt failure.
3. Private consumer source adoption and reviewed private canary. One bounded explicit activation of the target and credential setup, plus separately authorized non-ordinary prerequisites if needed. No standing activation before verified end-to-end evidence and resolution of any applicable safety gates. Once activated, ordinary eligible merges auto-deploy; verify digest/source and readiness in a single receipt.

## References

- https://docs.github.com/en/packages/working-with-a-github-packages-registry/working-with-the-container-registry
- https://docs.github.com/en/packages/learn-github-packages/about-permissions-for-github-packages
- https://docs.github.com/en/packages/learn-github-packages/configuring-a-packages-access-control-and-visibility
- https://docs.github.com/en/rest/packages/packages
- https://www.reddit.com/r/SelfHosting/comments/1w2u25d/ci_pipeline/ (community comparison; not security authority)
- https://www.reddit.com/r/selfhosted/comments/1s4row4/docker_registry_selfhosting/ (community experience; not proof of implementation)

The private-candidate receipt has a separate schema and no production pointer. The user-package REST endpoint documentation describes public packages, so authenticated private response behavior is not proven. A denied or ambiguous response fails closed; validate with a separately approved private canary before adoption. The next runtime integration must supply full-range release eligibility and exact health receipts before private production promotion is enabled. No actual publication, credentials, permissions, host install, activation or deployment in this source revision.

## Full-range classifier (source-only)

`scripts/release_classifier.py` accepts a trusted full local checkout at the exact candidate SHA, independently verified last successful deployed receipt and expected baseline identity, expected exact candidate identity, and independently reviewed per-target exact-path policy bound by its canonical SHA-256. The expected identities and policy must be obtained outside the candidate's control; the module does not authenticate receipts or fetch production state. A caller must not construct these inputs merely from candidate metadata or push.before. No production integration is enabled.

It walks every commit reachable from candidate but not baseline, checks each parent edge (including merge edges), and uses NUL-delimited raw diffs without rename detection so both endpoints of renames are classified. Shallow, missing, unrelated or ambiguous history, unsafe path encoding and mismatched identities are manual. Unknown paths default to manual. Database-related paths take precedence; sensitive paths, symlinks, executable files, submodules and policy changes cannot become ordinary by changing an allowlist. Exact reviewed file paths reduce accidental eligibility but cannot establish the safety of arbitrary code semantics; normal source review and exact-image CI are still mandatory, and reviewers must exclude sensitive operations even within an ordinary file. Documentation paths must be reviewed as having no runtime impact.

Future trusted integration must authenticate and retrieve the actual current successful deployed receipt, bind repository/target/source SHA/digest and reviewed policy identity, run from a trusted complete Git checkout without executing candidate code, preserve the bound decision privately, and revalidate current baseline, candidate and policy before any promotion. No private registry API canary, publication, production pointer advancement, host integration or activation is proved or enabled by this source-only module.

References: https://git-scm.com/docs/git-rev-list ; https://git-scm.com/docs/git-diff-tree ; https://docs.github.com/en/rest/commits/commits#compare-two-commits (300-file comparison limit).
