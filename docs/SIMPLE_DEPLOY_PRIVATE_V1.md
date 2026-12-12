# SIMPLE-DEPLOY PRIVATE v1 — extension design

**Status: design and publication guard; not activated.** Reuse the existing shared workflow, immutable registry digest, static host allowlist and per-target reconciler. Do not introduce a second deploy engine or change the proven public consumer path.

## Normal operating contract

After one-time reviewed private target activation, one ordinary eligible merge is sufficient: exact merged default-branch SHA -> GitHub-hosted ARM64 build -> automated synthetic tests and required exact-image audits -> private GHCR exact SHA/digest -> validated production pointer -> existing outbound pull reconciler -> exact running image/source and health receipt. No per-release owner command for the fixed ordinary operation. A failed gate does not promote or deploy; a failed deployment latches STOP and preserves evidence. Sensitive operations and unknown baseline-to-target classification stay manual. No retry/rollback/cleanup unless separately predeclared and approved.

## Shared GitHub-side work

- Bind private callers to repository event visibility and existing private-read-only profile. The source guard in this revision deliberately rejects private publication before registry login. Manifest/schema validation still accepts the reserved profile.
- Implement reviewed private package identity and **visibility proof before any push of private source**, including first publication and existing-name collision. Repository privacy does not establish package privacy. Do not change visibility or create/modify access policy automatically. Verify documented API support with synthetic tests and a separately authorized private canary; missing/403/404/ambiguous evidence fails closed. Never fall back to a public package. No private source, identity, registry credentials or private runtime evidence in public shared repository/CI logs/issues.
- Use caller GITHUB_TOKEN with contents:read and packages:write only on hosted runner. Build once; test and audit the exact candidate before promotion; exact digest and source label must survive transport. Support reviewed fixed application build/test profile (including base-image binding and exact-candidate inventory where required); no arbitrary host commands or secrets passed through manifests. Keep the existing public workflow unchanged for existing pinned public consumers. Reuse shared concurrency/promotion/receipt logic, not copy it into consumers.
- Classification must consider the complete proven production baseline to candidate; unknown, schema-changing, credential, trust/network or destructive work is not ordinary. Make deployment success mean host receipt, not just registry promotion or HTTP 200.

## Trusted runtime work (separate source lane)

Extend the existing RPi5_main executor, not a persistent privileged runner, webhook, or generic SSH service. Static target registry binds one private image to one fixed Compose identity and persistence configuration. Select an isolated host-owned, target-bound read-only credential profile; never read token values into chat or public logs. Public anonymous profile stays isolated. No credentials in Compose, manifest, workflow inputs, repo, receipt or command-line arguments. Missing/expired/denied credentials fail closed without anonymous or broader-token fallback. Preserve digest freeze, target lock, failure latch and exact identity/health receipt.

GitHub documents classic PAT read:packages for external registry pulls, with account/package read access; GITHUB_TOKEN is for Actions with granted package access, not an assumed long-lived host token. The classic-PAT option conflicts with the existing Auto-Live no-PAT-classic baseline; do not activate it silently. Review supported authentication alternatives and, if a dedicated narrowly scoped package-reader classic PAT is necessary, require an explicit policy exception and separately approved credential setup. Token scope alone is not package isolation: account access must be limited to the intended packages; rotation/expiry and revocation belong to the owner-controlled credential lifecycle. Do not assume GitHub App or fine-grained PAT supports GHCR Docker pulls without proof.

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

No actual private registry publication, credentials, permissions, host install, target activation, consumer adoption or deployment in this source revision.
