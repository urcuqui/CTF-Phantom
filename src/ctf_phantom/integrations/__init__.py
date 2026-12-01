"""Optional integrations with external benchmarks.

External benchmark results are imported and preserved as-is, normalised into records that are kept
separate from native CTF-Phantom experiments (results/external/<benchmark>/). They are never fed into
the CTF-specific pilot acceptance criteria A1-A12, and never re-scored by CTF-Phantom's evaluator.
"""
