# GlexBuild reusable native-toolchain Action

This experimental integration branch provides the reusable native preflight component from GlexBuild 0.3.2. It is independent from any application: the action verifies the selected pinned Xcode build, host CPU architecture, and both simulator and device SDKs, and suggests a local job count. It deliberately does not check out or build any external application, accept secrets, upload artifacts, dispatch jobs, or assert application readiness.

Use the composite Action from a caller workflow at a reviewed commit SHA and supply `profile` as `xcode-27.1-arm64` or `xcode-26.6-intel`. The caller selects its authorized runner, checks quota and owns the rest of the build, including all application credentials and encrypted artifacts. GitHub-hosted usage is billed to the calling workflow under GitHub's current billing rules. This Action cannot shift a private caller's usage to a public repository. No automatic workflows are present on this branch.

The Linux fixture tests cover both exact profiles, wrong host, Xcode/SDK mismatch and missing installations; they are not native tests. Run from `actions/glexbuild-native` with `python3 -m unittest test_native_preflight`.
