# Contributing

Thanks for improving CodeForge. Start with a GitHub issue for new features or significant design changes. Include your operating system, Python and compiler versions, and a minimal reproducible example for bug reports.

1. Fork and clone the repository.
2. Create a focused branch.
3. Add or update tests for changed behavior.
4. Run `python -m unittest discover -s tests -v`.
5. Open a pull request describing the motivation, behavior and validation.

Keep runtime dependencies minimal and use subprocess argument lists rather than shell strings. Do not include secrets or untrusted executables in examples. Document platform-specific limitations. Clearly identify AI-generated work when relevant and verify it before submitting. Treat users and contributors respectfully.
