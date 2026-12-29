# esphome-components-status

Work in progress. Compiles a sample of ESPHome external components with the previous and the current
stable ESPHome release, to see which ones a release broke.

Each component is built from its own example YAML, pinned to one commit, with dummy secrets. A failure in
both releases usually means the example or this harness is wrong, so only "builds with the previous
release, fails with the current one" counts as broken by the release. If a row about your component looks
wrong, please open an issue.

The `probe` workflow runs third-party code, so its jobs have no permissions and no secrets.
