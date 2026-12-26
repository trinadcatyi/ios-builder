# ios-builder

A standalone public native iOS build probe using Xcode's iPhoneOS SDK on GitHub Actions. This project tests building an unsigned ARM64 device executable and packaging it as an IPA.

## Combined build (one runner allocation)
- Run **Private IPA and Simulator - one Mac** on main, or update `security/private-probe-request.txt` to request a run.
- A single standard macOS ARM64 job checks out the pinned synthetic private source, compiles the unsigned physical-device ARM64 IPA and a separate Simulator executable using the same source, boots the newest available numbered iPhone (Pro Max preferred), installs, launches, verifies the running process, and captures the screen.
- Only after both validations pass, the job uploads one temporary artifact `PrivateProbe-combined-encrypted-arm64` containing `PrivateProbe.ipa.cms`, `PrivateProbe-simulator.png.cms`, and `SHA256SUMS`. Both IPA and screenshot are independently encrypted. Decrypt them outside GitHub with the separate user-owned recovery key.
- The resulting IPA is unsigned and requires separate signing before installation on an iPhone.
- **Diagnostic - public IPA only** and **Diagnostic - public iOS Simulator only** are manual-only standalone probes. They do not run for a normal combined build.
- One job means one runner allocation per attempt, not instant or queue-free CI. A failed retry may require another runner.

## Security and cost
- Public repository: source, commit history and logs can be seen by others. Encryption protects the contents of the uploaded IPA, not repository source or build-time data. Initial run 1 was a non-confidential public probe.
- The build uses a standard GitHub-hosted macOS runner, read-only repository permissions, commit-pinned actions, no persisted checkout credentials, and no pull-request trigger. Manual builds are restricted to the repository owner on main; push builds follow main branch write permissions.
- Encrypted files use AES-256-GCM and RSA-OAEP with a 3072-bit public certificate. The private key is not stored in GitHub. Its independent recovery archive must remain private.
- The combined private fixture job uploads only encrypted outputs, with one-day retention; no shared build caches are configured. The separate manual public Simulator demo may upload its non-confidential screenshot.
- CODEOWNERS describes ownership but is not a substitute for repository-level branch protection. Never commit credentials or confidential project files; .gitignore is a convenience, not a security boundary.
- No Apple credentials, deployment, proprietary game source, or private app binaries belong in this public probe. The only optional credential is a short-lived, read-only repository secret for the synthetic integration test below.
- For confidential apps, run a separate private workflow with a spending limit, or use an authorized private build environment. Do not use this repository for unrelated private workloads; follow GitHub Actions terms and limits.

## Private component integration smoke test
The combined workflow checks out a pinned, non-confidential synthetic fixture belonging to this public probe project from the owner's private repository, with sparse checkout restricted to the fixture. Git transport may retrieve additional objects; it is not a security boundary. It accepts no arbitrary private project paths. Compilation and private installation diagnostics are withheld from public logs. A fine-grained token limited to the empty test vault, Contents read-only, with a short expiry, must be installed as the `PRIVATE_SOURCE_TOKEN` Actions repository secret by the owner. Never commit or share the token. Revoke it and remove the secret after the test. Do not populate that vault with confidential material while the token is active. This experiment is not a guarantee of confidentiality or of unlimited free private-project CI. Actual proprietary builds require a separately assessed, authorized workflow.
