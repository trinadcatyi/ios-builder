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
- No Apple credentials, deployment, external secrets, proprietary game source, or private app binaries belong in this public probe.
- For confidential apps, run a separate private workflow with a spending limit, or use an authorized private build environment. Do not use this repository for unrelated private workloads; follow GitHub Actions terms and limits.
