Read README.md to get an overview of the project. 

Minimise context usage and errors:

 - When using the edit tool, only do one edit per calls, so the consequences of an error are localised
 - Avoid reading full files. Use "rg" or "grep" to find content then use the "read" tool with line ranges
 - Avoid `ls -R` or `find` - there are hidden directories with thousands of files such as mypy_cache or venv
 - Use `tree --gitignore` for orientation

 
