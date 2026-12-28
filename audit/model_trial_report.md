# Model trial report

One isolated headless trial was run for real in the authoring sandbox.
Docker was not available in that sandbox, so isolation was by directory
construction: the solve workspace contained only environment/ and
solution/, with tests/, audit/, checkpoints/ and milestones/ absent.
The verifier then ran in a separate full copy. No network was used.

Measured steps (see model_trial_log.jsonl for timestamps):

- isolated_workspace_prepared: duration_seconds=0.0, exit_code=n/a
- solve_sh_run: duration_seconds=0.048, exit_code=0
- verifier_run_separate_copy: duration_seconds=0.089, exit_code=0

Token figures in the log are labeled estimates for planning only.
They are not metered model usage and no timing here is a Docker
build timing. Container files are provided for reproduction.
