Read README.md to get an overview of the project. 

Minimise context usage and errors:

 - When using the edit tool, only do one edit per call, so the consequences of an error are localised
 - Avoid reading full files. Use "rg" or "grep" to find content then use the "read" tool with line ranges
 - Avoid `ls -R` or `find` - there are hidden directories with thousands of files such as mypy_cache or venv
 - Use `tree --gitignore` for orientation

Python / ruff conventions (./website/):

 - The backend runs Python 3.14, so `except A, B, C:` without parentheses (PEP 758) is valid — do NOT "fix" it by adding parentheses; the code is not broken.
 - This style is enforced: `ruff format` removes parentheses from such except clauses. Always run `uv run ruff check` and `uv run ruff format` from `./website/` before finishing.

 
