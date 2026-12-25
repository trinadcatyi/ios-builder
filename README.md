# ios-builder

A standalone public native iOS build probe using Xcode's iPhoneOS SDK on GitHub Actions. This project tests building an unsigned ARM64 device executable and packaging it as an IPA.

## Build
- Run **Build encrypted unsigned iOS IPA** on the default branch, or push a change to the probe or build configuration on main.
- Select a successful run and download the temporary `IPAProbe-encrypted-arm64` artifact.
- The artifact contains only an authenticated encrypted envelope and a checksum of the encrypted file. The owner decrypts it outside GitHub using the separately stored private recovery key.
- The resulting IPA is unsigned and must be signed separately before installation on a physical iPhone.

## Security and cost
- Public repository: source, commit history and logs can be seen by others. Encryption protects the contents of the uploaded IPA, not repository source or build-time data. Initial run 1 was a non-confidential public probe.
- The build uses a standard GitHub-hosted macOS runner, read-only repository permissions, commit-pinned actions, no persisted checkout credentials, and no pull-request trigger. Manual builds are restricted to the repository owner on main; push builds follow main branch write permissions.
- Encrypted files use AES-256-GCM and RSA-OAEP with a 3072-bit public certificate. The private key is not stored in GitHub. Its independent recovery archive must remain private.
- Only encrypted outputs are uploaded, with one-day retention; no shared build caches are configured.
- CODEOWNERS describes ownership but is not a substitute for repository-level branch protection. Never commit credentials or confidential project files; .gitignore is a convenience, not a security boundary.
- No Apple credentials, deployment, proprietary game source, or private app binaries belong in this public probe. The only optional credential is a short-lived, read-only repository secret for the synthetic integration test below.
- For confidential apps, run a separate private workflow with a spending limit, or use an authorized private build environment. Do not use this repository for unrelated private workloads; follow GitHub Actions terms and limits.

## Private component integration smoke test
`Private source integration test` retrieves only a pinned, non-confidential synthetic fixture belonging to this public probe project from the owner's private repository. It does not retrieve the entire repository or accept arbitrary project paths. Compilation logs are suppressed and only the encrypted iOS IPA envelope is uploaded. A fine-grained token limited to the empty test vault, Contents read-only, with a short expiry, must be installed as the `PRIVATE_SOURCE_TOKEN` Actions repository secret by the owner. Never commit or share the token. Revoke it and remove the secret after the test. Do not populate that vault with confidential material while the token is active. This experiment is not a guarantee of confidentiality or of unlimited free private-project CI. Actual proprietary builds require a separately assessed, authorized workflow.
