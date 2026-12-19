# CodeForge CLI

A lightweight local toolkit for compiling, checking and regression-testing C and C++ programs. CodeForge uses the compilers you already have rather than introducing another compiler or build system.

**Status:** early release (v0.1.0). Feedback, bug reports and contributions are welcome.

## Why CodeForge?

Small C/C++ projects, classroom exercises and standalone utilities often need the same repetitive steps: compile with useful warnings, run input/output tests, catch runtime memory errors and keep a readable report. CodeForge provides a consistent workflow for these tasks.

- Discover GCC and Clang compilers.
- Compile C11 or C++17 programs, including multiple source files.
- Check syntax and compiler warnings; optionally fail on warnings.
- Run JSON-defined test cases with expected output and exit status.
- Opt into AddressSanitizer and UndefinedBehaviorSanitizer.
- Generate JSON for automation or a standalone HTML report for humans.
- No third-party Python runtime dependencies.

## Quick start

Requirements: Python 3.10+ and GCC or Clang on PATH. The default toolchain selects GCC/G++ first, then Clang/Clang++.

Clone this repository and from its root run:

```sh
python -m codeforge doctor
python -m codeforge check examples/hello.c --werror
python -m codeforge test examples/sum.cpp --cases examples/cases.json --report reports/results.html
```

For a globally usable command within your virtual environment:

```sh
python -m venv .venv
# Linux/macOS:
source .venv/bin/activate
# Windows PowerShell instead: .venv\Scripts\Activate.ps1
python -m pip install .
codeforge --help
```

Run the compiler and all four example cases. The report includes compiler diagnostics, execution durations and outputs.

## Commands

| Command | Purpose |
|---|---|
| `codeforge doctor` | Locate installed GCC/Clang tools |
| `codeforge check main.c --werror` | Syntax checks and warnings |
| `codeforge build main.cpp -o build/app` | Compile and link |
| `codeforge test main.cpp --cases cases.json` | Build and run expected-output tests |

Build or test multiple translation units:

```sh
codeforge build src/main.cpp src/math.cpp -I include --std c++20 -o build/app
codeforge test examples/sum.cpp --cases examples/cases.json --sanitize --timeout 5 --report reports/results.json
```

Use an explicit compiler with `--compiler clang++`. See subcommand help for build timeout, includes, standards and exact-output options. On Windows, use an output name ending in .exe and install a compatible GCC or Clang toolchain.

### Test case format

```json
[
  {
    "name": "addition",
    "stdin": "2 3\n",
    "stdout": "5\n",
    "exit_code": 0,
    "args": []
  }
]
```

Only stdout is required (a string). stdin, args, and name are optional. The expected exit code defaults to zero. Leading/trailing whitespace is trimmed unless `--exact` is set. Stderr is captured for diagnostics, not compared. Each execution has a default three-second timeout.

Exit codes: 0 = passed; 1 = check/build/test failed; 2 = invalid configuration or usage.

## Safety and scope

CodeForge executes compiled programs with your own account privileges. **Only compile and run code you trust.** It is not a sandbox; timeouts are not an isolation or resource-control mechanism. Programs can read or modify files and start child processes. Reports include local command paths and program output; review them before sharing.

Checks use compiler diagnostics, not a dedicated semantic static-analysis engine. Sanitizer coverage depends on the compiler/runtime and only detects issues on executed paths. Leak detection needs a compatible runtime; container tracing may prevent LeakSanitizer from working. This release targets simple single-language C/C++ builds, not mixed-language projects or full CMake/Make dependency management. Linux/GCC is the locally verified environment; other toolchains are intended but not yet verified.

## Development

```sh
python -m unittest discover -s tests -v
```

See [CONTRIBUTING.md](CONTRIBUTING.md) for contributions, [ROADMAP.md](ROADMAP.md) for planned work and [SECURITY.md](SECURITY.md) for security reports.

## License and development disclosure

MIT licensed; see [LICENSE](LICENSE). The initial implementation and tests were created with AI assistance. The maintainer should review contributions and verify behavior before releases.
