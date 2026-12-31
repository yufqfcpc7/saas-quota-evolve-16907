# Audit pipeline

verify_all.sh runs the full local pipeline. The baseline case must
fail, the reference and alternate patches must pass, negative controls
must be rejected, mutants must be killed, milestone checkpoints must
replay, the synthetic seed must reproduce, the SPDX inventory and
compliance scan must be clean, and SHA256SUMS must verify.

compliance_scan.py supports --out-dir for report output and is read
only without it. Live container acceptance and any external model
trial are host steps, no trial evidence is fabricated in this tree.
