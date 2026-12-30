# ios-builder

A standalone public native iOS build probe using Xcode's iPhoneOS SDK on GitHub Actions. This project tests building an unsigned ARM64 device executable and packaging it as an IPA.

## Combined build (one runner allocation)
- Run **Private IPA and Simulator - one Mac** on main, or update `security/private-probe-request.txt` to request a run.
- A single standard macOS ARM64 job checks out the pinned synthetic private source, compiles the unsigned physical-device ARM64 IPA and a separate Simulator executable using the same source, boots the newest available numbered iPhone (Pro Max preferred), installs, launches, verifies the running process, and captures the screen.
- Only after both validations pass, the job uploads one temporary artifact `PrivateProbe-combined-encrypted-arm64` containing `PrivateProbe.ipa.cms`, `PrivateProbe-simulator.png.cms`, and `SHA256SUMS`. Both IPA and screenshot are independently encrypted. Decrypt them outside GitHub with the separate user-owned recovery key.
- The resulting IPA is unsigned and requires separate signing before installation on an iPhone.
- **Diagnostic - public IPA only** and **Diagnostic - public iOS Simulator only** are manual-only standalone probes. They do not run for a normal combined build.
- One job means one runner allocation per attempt, not instant or queue-free CI. A failed retry may require another runner.

## Real public audit run (audit branch only)

Select the `audit/public-probe-checks` branch in the manual dispatch dialog for each existing workflow: **Diagnostic - public IPA only** and **Diagnostic - public iOS Simulator only**. These audit-branch jobs require the repository owner and use the standard `xcode-27` runner. They have no private-source inputs and do not upload artifacts or create caches. Instead, they check and hash the locally built public outputs and verify a byte-for-byte CMS round trip with ephemeral test certificates. The temporary outputs are not downloadable after the runner terminates. Inspect the public job results for the real Xcode and SDK version, compilation, simulator launch, and integrity checks. The existing main branch is unchanged.

## Offline checks for the standalone public probes

The two manual public diagnostic workflows target the standard ARM64 `xcode-27` image and explicitly select Xcode 27.1. They stop if the installed version, architecture, or relevant SDK differs. The simulator diagnostic selects an available iOS 27.1 iPhone rather than an incompatible newer runtime.

From the repository root, with Python 3, PyYAML, Bash and OpenSSL 3 installed:

```sh
python3 -m unittest discover -v -s tests
```

The tests check the public workflows, Bash syntax, simulated toolchain preflight, synthetic simulator manifests, and the existing public CMS artifact format with a fixed public fixture and ephemeral test keys. The CMS tests cover round-trip recovery, randomized encryption, wrong-key rejection and a corrupted artifact. They do not read the repository certificate, fetch confidential inputs, require GitHub secrets or start a CI run. A real macOS run is still necessary to verify Xcode compilation and simulator behavior. These checks do not apply to the separate private integration workflow.

## Security and cost
- Public repository: source, commit history and logs can be seen by others. Encryption protects the contents of the uploaded IPA, not repository source or build-time data. Initial run 1 was a non-confidential public probe.
- The build uses a standard GitHub-hosted macOS runner, read-only repository permissions, commit-pinned actions, no persisted checkout credentials, and no pull-request trigger. Combined runs and reruns are restricted to the repository owner on main; the reviewed fixture commit, public build scripts, bundle metadata and encryption recipient are pinned. These checks are defense in depth, not a substitute for repository-level permissions.
- Encrypted files use AES-256-GCM and RSA-OAEP with a 3072-bit public certificate. The private key is not stored in GitHub. Its independent recovery archive must remain private.
- The combined private fixture job uploads only encrypted outputs, with one-day retention; no shared build caches are configured. The separate manual public Simulator demo may upload its non-confidential screenshot.
- CODEOWNERS describes ownership but is not a substitute for repository-level branch protection. Never commit credentials or confidential project files; .gitignore is a convenience, not a security boundary.
- No Apple credentials, deployment, proprietary game source, or private app binaries belong in this public probe. The only optional credential is a short-lived, read-only repository secret for the synthetic integration test below.
- For confidential apps, run a separate private workflow with a spending limit, or use an authorized private build environment. Do not use this repository for unrelated private workloads; follow GitHub Actions terms and limits.

## Private component integration smoke test
The combined workflow checks out a pinned, non-confidential synthetic fixture belonging to this public probe project from the owner's private repository, with sparse checkout restricted to the fixture. Git transport may retrieve additional objects; it is not a security boundary. It accepts no arbitrary private project paths. Compilation and private installation diagnostics are withheld from public logs. The fixture's exact Git blob is verified and the temporary checkout is removed before compiling. Device builds strip local/debug symbols and run a fail-closed package check for the synthetic fixture: only the executable and Info.plist are allowed; source, debugging members and unexpected files are rejected. This package whitelist is fixture-specific, not a generic game asset packager. A fine-grained token limited to the empty test vault, Contents read-only, with a short expiry, must be installed as the `PRIVATE_SOURCE_TOKEN` Actions repository secret by the owner. Never commit or share the token. Revoke it and remove the secret after the test. Do not populate that vault with confidential material while the token is active. This experiment is not a guarantee of confidentiality or of unlimited free private-project CI. Actual proprietary builds require a separately assessed, authorized workflow.

## Owner security checklist (repository settings)
- Keep the public build repository writable only by trusted identities, enforce protection/rulesets on main, and block branch deletion and force pushes. Require review when a second trusted reviewer exists. CODEOWNERS is not enforced without the corresponding rules.
- Revoke any credential exposed outside GitHub secrets; replace it with a short-lived fine-grained read-only token restricted to the synthetic test vault. Do not store any valuable source in a vault accessible via an exposed token.
- Use two-factor authentication and review collaborators, GitHub App access and Actions permissions. Do not expose build logs or secrets to untrusted PRs.
- For an actual paid product, keep licensing decisions, signing keys and sensitive logic server-side. A compiled IPA can still be reverse engineered; stripping symbols does not prevent copying.
- Standard public hosted runners and the listed public-repo protections do not require a paid runner, but legitimate usage terms and service limits still apply.

