Read README.md to get an overview of the project. 

Minimise context usage and errors:

 - When using the edit tool, only do one edit per call, so the consequences of an error are localised
 - Avoid reading full files. Use "rg" or "grep" to find content then use the "read" tool with line ranges
 - Avoid `ls -R` or `find` - there are hidden directories with thousands of files such as mypy_cache or venv
 - Use `tree --gitignore` for orientation

Python / ruff conventions (./website/):

 - The backend runs Python 3.14, so `except A, B, C:` without parentheses (PEP 758) is valid — do NOT "fix" it by adding parentheses; the code is not broken.
 - This style is enforced: `ruff format` removes parentheses from such except clauses. Always run `uv run ruff check` and `uv run ruff format` from `./website/` before finishing.

Static type checking (./website/):

 - `ty` is a QA gate: run `uv run ty check` from `./website/` before committing and treat any real diagnostics as blockers, just like test failures.
 - It is also enforced in CI, so a clean local `ty check` is required for a green build.
 - Some Django dynamics (reverse relations, admin decorators, migrations) are invisible to `ty`; existing suppressions are documented in `pyproject.toml` or with inline `# ty: ignore[...]` comments. Prefer fixing genuine type errors to adding new suppressions; if a suppression is unavoidable, keep it as narrow as possible and explain why.

BDD contract suite — guardrails, not a functional spec:

 - The contracts the system enforces (permission boundaries, ownership rules, audit trails) live as Gherkin feature files in `website/tests/features/`, with step definitions in `website/tests/step_defs/`. They are deliberately guardrails: the rules a human wants enforced, not an exhaustive description of functionality.
 - Treat the feature files as the contract. If a change conflicts with a scenario, stop and raise it — never edit a scenario to fit the code. Contract changes are human decisions.
 - Step definitions follow the rules stated in `website/tests/step_defs/shared_steps.py`: `Given` may arrange via the ORM; `When`/`Then` go through HTTP and assert on JSON responses only; sqids come from API responses, never the database.
 - When the system gains a new rule it must enforce, that rule starts as a scenario. Never weaken a feature file, a step definition, or an existing test to make a change pass.

 
