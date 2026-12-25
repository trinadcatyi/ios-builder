# ios-builder

A standalone public native iOS build probe using Xcode's iPhoneOS SDK on GitHub Actions. This project tests building an unsigned ARM64 device executable and packaging it as an IPA.

## Build
- Run **Build unsigned iOS IPA** from the Actions tab, or push a change to the probe or build script on main.
- Select the successful run and download the temporary `IPAProbe-unsigned-arm64` artifact.
- Extract `IPAProbe.ipa` and verify its SHA-256 using the accompanying checksum.
- The IPA has no distribution signature. It must be signed separately before installation on a physical iPhone.

## Security and cost
- Public repository: source, logs, and test artifacts can be seen by others.
- The workflow uses a standard GitHub-hosted macOS runner and read-only repository permissions.
- No Apple credentials, deployment, external secrets, proprietary game source, or private app binaries belong in this public probe.
- For confidential apps, run a separate private workflow with a spending limit, or use an authorized private build environment.
- Do not use this repository for unrelated private workloads; follow GitHub Actions terms and limits.
