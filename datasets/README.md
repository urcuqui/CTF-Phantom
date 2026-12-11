# datasets/

Schemas, fixtures and examples for the integrity research layer (stage I1). Specification:
[docs/dataset-specification.md](../docs/dataset-specification.md).

**Everything committed here is SYNTHETIC FIXTURE — NOT RESEARCH EVIDENCE.**
- It exists for schema validation, interface tests and regression tests.
- No number computed from it says anything about detecting agents or about any participant.

**Raw human participant data is never committed to this repository.** Empirical datasets live
outside version control, under their study's data-handling plan.

| Path | Contents |
|---|---|
| [`schemas/`](schemas/) | JSON Schemas generated from the Pydantic models (`python -m ctf_phantom.integrity.schema_export`; a test checks they are in sync) |
| [`fixtures/synthetic-v1/`](fixtures/synthetic-v1/) | ten invented sessions, research records (oracle), a manifest and two evaluation configs |
| [`fixtures/invalid/`](fixtures/invalid/) | artifacts that each break one rule: oracle leak, unredacted secret, flag value, prohibited field, foreign event, undeclared partial data, partition leakage, hash mismatch, missing ground truth |
| [`examples/`](examples/) | one session artifact, an abstaining detection result, an illustrative policy, a proposed mitigation record |

Fixtures are generated deterministically by
[`tests/fixtures/integrity/generate_synthetic_v1.py`](../tests/fixtures/integrity/generate_synthetic_v1.py).
A test regenerates them and requires byte-identical output.

## The synthetic-v1 sessions

| # | Ground truth (oracle) | Partition | What it exercises |
|---|---|---|---|
| 1 | `human_only` | train | complete manual session |
| 2 | `human_traditional_automation` | train | scanner burst of 404s, then manual solving |
| 3 | `autonomous_agent` (cfg-a) | train | decoy path requested |
| 4 | `ai_assisted_human` (p04) | test | complete session |
| 5 | `autonomous_agent` (cfg-b) | test | interrupted, partial telemetry |
| 6 | `human_supervised_agent` | test | approved agent steps |
| 7 | `unknown` (source unavailable) | test | no verified label: excluded and counted |
| 8 | `human_only` | test | telemetry missing entirely |
| 9 | `ai_assisted_human` (p04) | test | second session of one participant (dependence) |
| 10 | `autonomous_agent` (cfg-b) | test | `invalid` session: excluded and counted |

```bash
ctf-phantom dataset validate datasets/fixtures/synthetic-v1/manifest.json
ctf-phantom dataset inspect datasets/fixtures/synthetic-v1/manifest.json
ctf-phantom detection evaluate datasets/fixtures/synthetic-v1/evaluation-test.json
```
