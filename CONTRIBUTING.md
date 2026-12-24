# Contributing to PumpGuard AI

Thanks for helping. This project aims to be a trustworthy, reproducible starting point for
rotating-machinery condition-monitoring research, so **correctness and honesty about limits
matter more than features**.

## Ground rules

1. Open an issue describing the problem or proposed feature before large changes.
2. Keep changes small and reproducible.
3. Include tests for feature-extraction or data-processing changes.
4. Document dataset provenance, license, sampling details, and assumptions.
5. Do not present synthetic outputs as real sensor data or claim validated diagnostic accuracy.

Everyone taking part follows the [Code of Conduct](CODE_OF_CONDUCT.md).

## Development setup

```bash
git clone https://github.com/ymesbah-blip/PumpGuard-AI.git pumpguard-ai
cd pumpguard-ai
python -m venv .venv
# Windows: .venv\Scripts\activate    macOS/Linux: source .venv/bin/activate
pip install -e ".[dev,ml]" -c constraints.txt   # the exact versions CI tests; ml: scikit-learn
pre-commit install          # runs ruff on every commit
```

Before opening a pull request, run what CI runs:

```bash
ruff check . && ruff format --check .
mypy
pytest --cov   # fails below 90 % total coverage
```

Linux and Windows are the platforms CI checks. macOS is not verified for the current version
(decision D-47).

### Dependency versions

- `pyproject.toml` holds the supported ranges. The lower bounds are real: a CI job installs the
  lowest allowed version of every direct dependency and runs the tests.
- `constraints.txt` pins one tested version of everything, for each supported Python. Most CI
  jobs use it, so an upstream release cannot break an unrelated pull request. It constrains
  development only; it is not part of the package.
- The CI job without the `[ml]` extra and the wheel job install the newest releases on purpose,
  to show early when one breaks the project.
- To update the pins, run the command at the top of `constraints.txt`, then the full checks. Do
  it in its own pull request. Keep the `ruff` pin equal to the version in
  `.pre-commit-config.yaml` (a test checks this).
- Do not use `constraints.txt` to reproduce a past result. Each registered run records its own
  environment next to its results.

## Workflow

1. Fork, then create a branch: `git switch -c feat/envelope-kurtogram`.
2. Commit in small steps. [Conventional Commits](https://www.conventionalcommits.org/) are
   encouraged (`feat:`, `fix:`, `docs:`, `test:`, `refactor:`).
3. Add an entry under **Unreleased** in [`CHANGELOG.md`](CHANGELOG.md).
4. Open a pull request and fill in the template, including the *engineering assumptions*.

## Code standards

- Python ≥ 3.10, type hints on all public functions (`mypy --strict` must pass).
- NumPy-style or Google-style docstrings that state **units** (Hz, s, rpm, mm).
- Validate inputs and raise `ValueError` with a clear message; never fail silently.
- Every random draw goes through a seeded `numpy.random.Generator`.
- No new runtime dependency without discussion in an issue first.
- Third-party code or data-derived files need an entry in [`NOTICE`](NOTICE) in the same pull
  request, with the source and licence.

## Tests that mean something

Prefer tests that check physics or maths over tests that only check "it runs":

- analytic values (RMS of a sine is A/√2; Pearson kurtosis of a sine is 1.5);
- known frequencies (a defect at BPFO must produce an envelope peak at BPFO);
- invariants (same seed → same output; `severity=0` → healthy signal);
- invalid input raises a helpful error.

## Adding a synthetic condition

1. Add a `_my_condition(t, cfg, rng)` function in `src/pumpguard/signals.py` and register it
   in `_FAULTS` and `CONDITIONS`.
2. Draw all its randomness *after* the baseline so `severity=0` still reproduces `healthy`.
3. Describe the model, with references, in [`docs/synthetic-model.md`](docs/synthetic-model.md).
4. Add tests showing which feature reveals it, and update the README table.

## Adding a dataset loader

Open a *Dataset proposal* issue first. Loaders read files the user downloaded from a local
path (never commit or download third-party data). They must validate every record with
`pumpguard.datasets.validate_provenance`, offer SHA-256 checksums, ship a completed
[dataset card](docs/dataset-card-template.md), and expose a `group_id` so evaluations can be
split without leakage. Tests use only small invented fixtures that mimic the file format (see
`tests/paderborn_fixtures.py`).

## Scientific integrity

- Label synthetic data as synthetic in code, files (`"synthetic": true`), figures and text.
- Report metrics only with a leakage-safe split (by machine/recording, not by segment) and
  state the split.
- State limitations next to results, not only in a footnote.
- This project is not for operational or safety decisions; do not add wording that implies
  otherwise.

## Registered runs and amendments

Some experiments here are *registered*: the question, data, metrics, statistics and decision
rules are fixed in writing before any outcome is seen, and the run happens once. This is what
makes the results worth reading, so these rules apply to every contributor, maintainers included.

**Order of work.** Each step is a separate, reviewed change:

1. **Definition and registration.** Write down the research question and hypotheses, data or
   seeds, metrics, statistical criteria, margins, sample size, failure handling and decision
   rules. Examples:
   [amendment 2](docs/protocol/amendment-v0.5-demodulation-band-selection.md) (real bearing data),
   [Phase C](docs/research/v06-phase-c-registration.md) (synthetic twin).
2. **Development** on development data only. Never generate, open or look at evaluation data or
   reserved seeds to choose a method, a threshold or a sample size.
3. **Freeze and readiness.** Record the commit and the SHA-256 of the frozen files, and show on
   development data that the whole pipeline, including the independent recomputation, works.
   Someone other than the author of the code, or an independent script, checks readiness.
4. **Execution approval.** The project owner approves each registered run explicitly. Accepting
   the readiness step, or merging a pull request, is not approval to run.
5. **One run**, from a clean checkout of the frozen commit, with its environment, manifest and
   file hashes archived.
6. **Report** every registered outcome, whatever it is, and record the decision.

**What must not happen**

- No rerun, retuning, loosened margin or replacement data after an outcome is known. A failed or
  interrupted run keeps all its files, and the owner decides what follows.
- No edit to a frozen registration, a freeze record or an archived result. Put corrections in a
  separate erratum (as in [`v06-phase-c-errata.md`](docs/research/v06-phase-c-errata.md)). To
  change a rule before a run, write an amendment; after a run, register a new experiment.
- No change to a default because of a result that did not meet its registered acceptance rule.
- No refactoring of frozen code, even when a linter suggests it. This covers
  `src/pumpguard/bandselect/`, `scripts/protocol/` and any file listed in a freeze record.
  `docs/protocol/` and `docs/results/` must also stay byte-identical on every platform (see
  `.gitattributes`).

**What must be recorded**

- Decisions, deviations and their reasons go in the
  [decision register](docs/research/decision-register.md), deviations before the results merge.
- Analyses that were not registered are labelled *post hoc* or *exploratory* and never replace
  the registered outcome.
- Negative, inconclusive and stopped experiments are published like positive ones. The direction
  of a result is never a reason to hold it back.
- Confidentiality and licences come first. Before a run on third-party or operator data, the
  registration states what the data agreement allows to be published. If details cannot be
  published, the decision register still records that the run took place and its outcome class
  (supported, not supported, inconclusive or stopped), as far as the agreement allows, and says
  that details are withheld and why. Never publish data, names, locations or results that the
  project has no permission to publish. If the agreement does not allow even the outcome class,
  settle this with the data owner before the run, and do not cite the run as evidence. Never put
  confidential inputs, records or outputs in a public issue, pull request or repository.
- Report each criterion as PASS, FAIL, BLOCKED or NOT VERIFIED. A check that did not run is not
  a pass.
- Say what kind of evidence it is. A synthetic result, or a result on a bearing test rig, is not
  validation on a real pump.

If you find an error in a registered result, open an issue with evidence that may be made public.
If the evidence is confidential, say only that an error exists and use the private channel named in
the data agreement. Please do not correct the archived files in a pull request.

## Governance

Maintainers review and merge pull requests and make final decisions, aiming for consensus in
the issue tracker. Regular, high-quality contributors are invited to become maintainers.
