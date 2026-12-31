# Milestones

DAG.json defines four milestones in dependency order. Each node names
its checkpoint directory under checkpoints. Checkpoint verify scripts
run the matching verifier classes with python3 -B, redirect output to
a temporary file, check exit codes explicitly, and run the compliance
scan into a temporary directory. audit/verify_milestones.py replays
each capability behaviourally, using the baseline for M1 and the
reference patch in a throwaway copy for M2 to M4.
