# Isolated Blind Model Trial Report

## Protocol

This trial ran an independent external AI model (`gemini-4-carbon-low` via Google Gemini API in an isolated read-only clean-room session with zero filesystem/shell tool calls) on a physically isolated clean-room workspace containing only the starter source tree and `instruction.md`. Hidden tests, solutions, checkpoints, and audit files were absent during every model turn and were never shown or applied to the trial workspace.

## Measured Results

| Step | Stage | Model | Input / Output Tokens (API Metered) | Wall Time | Outcome |
| ---: | :--- | :--- | :--- | ---: | :--- |
| 1 | blind_model_attempt_m1 | gemini-4-carbon-low | 21505 / 987 | 11.363 s | edited 1 file(s) |
| 2 | blind_model_attempt_m2 | gemini-4-carbon-low | 19191 / 4695 | 45.837 s | edited 3 file(s) |
| 3 | blind_model_attempt_m3 | gemini-4-carbon-low | 20945 / 230 | 6.236 s | edited 0 file(s) |
| 4 | blind_model_attempt_m4 | gemini-4-carbon-low | 18630 / 3167 | 41.792 s | edited 0 file(s) |
| 5 | blind_model_live_grading | gemini-4-carbon-low (cumulative clean-room diff) | 0 / 0 | 53.984 s | exit 1; Ran 47 tests in 18.270s / FAILED (failures=18, errors=12) |

## Calibration Summary

- Total API-metered tokens consumed: `80271` input tokens, `9079` output tokens.
- Distinct files modified autonomously by the blind model: `4` (`environment/app/billing.py, environment/app/documents.py, environment/app/http_api.py, environment/app/tenants.py`).
- Complete unified diff preserved in `audit/model_trial_diff.patch` (`13279` bytes), verified clean with `git apply --check`.
- Final blind model live grading outcome: `exit 1` (`exit 1; Ran 47 tests in 18.270s | FAILED (failures=18, errors=12)`).
