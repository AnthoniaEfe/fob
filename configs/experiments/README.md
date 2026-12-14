# Experiment configs in this directory are immutable once a run has used them.
# Create a new versioned file instead of editing a config that has already run.

- `baseline_v1.yaml` — M7 5-instance offline pilot (`pilot__*` IDs +
  `tests/fixtures/pilot_5.json`). Do not reuse for live Lite/Verified scoring;
  cut a new file with real frozen IDs.
