# Agent Instructions for singer-python

singer-python is the library that Singer taps use to write schemas, records and state, and to transform records to match a schema. This repo is public: keep customer data and internal hostnames out of code, tests and this file.

## Commands

CI runs Python 3.11. `make` does not work there: the `Makefile` checks for Python 3.5.2.

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -e '.[dev]' nose2 pylint

# All tests
nose2 -v -s tests

# One test
nose2 -v -s tests test_transform.TestTransform.test_boolean_transform
```

The pylint command, with its list of disabled checks, is in `.circleci/config.yml`.

## Changing behavior

Taps pin an exact version, so a change reaches a tap only when the tap bumps. It can then change the data in every destination of that tap.

- Name each behavior change in `CHANGELOG.md` and in the PR.
- Treat the text of `SchemaMismatch` as part of the API. tap-jira searches it for a type list with `"null"` last.
- `Transformer.transform_recur` moves `"null"` to the end of the type list in the caller's schema. The text above depends on that, so do not remove it without changing those taps first.

## Choosing tests

- Write a Hypothesis property when the code follows a rule over many inputs: schema and type conversion, state, parsers, validators.
- Write an example test for a single case and for glue code.
- Start a bug fix with a failing test. Make it a property if the bug broke a rule.
- Before adding another example, check that it catches a bug the existing tests miss. Do not add tests to raise coverage.
- Delete a test only when another test catches the same bugs. Say so in the PR.
- After changing logic, run mutation testing on that module. Kill each surviving mutant with a test, or say in the PR why it stays. CI does not run this.

For mutation testing, run `pip install mutmut` and put this in `pyproject.toml`:

```toml
[tool.mutmut]
source_paths = ["singer"]
only_mutate = ["singer/transform.py"]
pytest_add_cli_args_test_selection = ["tests"]
process_isolation = "forkserver"
```

```bash
mutmut run
mutmut results
```

Keep the `process_isolation` line: without it, Hypothesis tests fail on their second run in one process, and mutants count as killed when they are not. Do not commit this config or the `mutants/` folder.
