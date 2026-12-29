# esphome-components-status

Work in progress. Compiles a sample of ESPHome external components with the previous and the current
stable ESPHome release, to see which ones a release broke.

Each component is built from its own example YAML, pinned to one commit, with dummy secrets and obvious
placeholders filled in. If an example does not pass `esphome config`, up to two more are tried, and both
releases are always compared on the same one. "Broke" means the same
input built with the previous release and fails with the current one. A component that fails on both is only
blamed when the compiler error is inside its own source files; otherwise the row says "not conclusive",
because the example or this harness may be wrong. The workflow runs every Monday against the two latest
monthly releases and the current commit of each repository. If a row about your component looks
wrong, please open an issue.

The `probe` workflow runs third-party code, so its jobs have no permissions and no secrets.
