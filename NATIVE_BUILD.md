# GlexBuild native execution infrastructure

The public repository now contains the portable GlexBuild CLI, the pinned
native toolchain action, and a direct manual native build/test workflow for
repository-associated, committed public source under `projects/`.
This is a real build executor, not a simulator of a build: it calls the selected
local Xcode/Bazel/Swift command with pinned native environment and records the
process result. A process exit is not native app quality evidence.

The workflow does not accept arbitrary repository URLs, confidential payloads,
secrets, private checkouts or untracked project files. It does not upload raw
logs, caches, IPA, or screenshots. The public standard runner workflow is
not a transport for closed application builds. Generic CLI functions can also
run in separately authorized private CI or on an authorized local computer.

Profiles: Xcode 27.1 / ARM64 / iOS SDK 27.1; Xcode 26.6 / Intel / iOS SDK
26.5. Both simulator and device SDKs and the Xcode build version are checked.
`python3 -m unittest discover -s tests` in actions/glexbuild-native runs
portable regression tests; the native job requires real macOS tooling and a
committed project. It is not enabled on the main branch by this commit. No
native application build has been dispatched on this candidate.
