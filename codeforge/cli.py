"""Local compiler and regression-test orchestration for trusted C/C++ projects."""
from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass, field
import html
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

from . import __version__


class ForgeError(Exception):
    """Invalid configuration or unavailable tool."""


@dataclass
class Result:
    name: str
    passed: bool
    duration_ms: int
    exit_code: int | None = None
    stdout: str = ""
    stderr: str = ""
    message: str = ""
    command: list[str] = field(default_factory=list)


def execute(command: list[str], *, name: str, timeout: float,
            cwd: Path, stdin: str = "") -> Result:
    start = time.monotonic()
    try:
        run = subprocess.run(command, cwd=cwd, input=stdin, text=True,
                             encoding="utf-8", errors="replace",
                             capture_output=True, timeout=timeout, check=False)
        return Result(name, run.returncode == 0,
                      round((time.monotonic() - start) * 1000), run.returncode,
                      run.stdout, run.stderr, command=command)
    except subprocess.TimeoutExpired as exc:
        def decode(value):
            return value.decode("utf-8", "replace") if isinstance(value, bytes) else value or ""
        return Result(name, False, round((time.monotonic()-start)*1000),
                      stdout=decode(exc.stdout), stderr=decode(exc.stderr),
                      message=f"Timed out after {timeout:g}s", command=command)
    except OSError as exc:
        return Result(name, False, round((time.monotonic()-start)*1000),
                      message=str(exc), command=command)


def choose_compiler(sources: list[Path], requested: str | None) -> tuple[str, str]:
    suffixes = {p.suffix for p in sources}
    if suffixes - {".c", ".cpp", ".cc", ".cxx", ".C"}:
        raise ForgeError("Sources must have .c, .cpp, .cc, .cxx or .C extensions.")
    if ".c" in suffixes and len(suffixes) > 1:
        raise ForgeError("Mixed C and C++ builds are not supported; use one language per invocation.")
    cpp = ".c" not in suffixes
    standard = "c++17" if cpp else "c11"
    names = [requested] if requested else (["g++", "clang++"] if cpp else ["gcc", "clang"])
    for name in names:
        if name and (found := shutil.which(name)):
            return found, standard
    raise ForgeError("No supported compiler found. Install GCC or Clang or set --compiler.")


def compile_sources(args, output: Path, *, syntax_only=False) -> Result:
    sources = [Path(p).resolve() for p in args.sources]
    for path in sources:
        if not path.is_file():
            raise ForgeError(f"Source not found: {path}")
    compiler, standard = choose_compiler(sources, args.compiler)
    flags = [f"-std={args.std or standard}", "-Wall", "-Wextra", "-Wpedantic"]
    if args.werror:
        flags.append("-Werror")
    if args.sanitize and not syntax_only:
        flags.extend(["-g", "-O1", "-fsanitize=address,undefined", "-fno-sanitize-recover=all", "-fno-omit-frame-pointer"])
    for include in args.include:
        flags.extend(["-I", str(Path(include).resolve())])
    if syntax_only:
        flags.append("-fsyntax-only")
    command = [compiler, *flags, *map(str, sources)]
    if not syntax_only:
        command.extend(["-o", str(output)])
    return execute(command, name="Compiler checks" if syntax_only else "Build",
                   timeout=args.build_timeout, cwd=Path.cwd())


def load_cases(path: Path) -> list[dict]:
    try:
        cases = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, ValueError) as exc:
        raise ForgeError(f"Cannot read test cases: {exc}") from exc
    if not isinstance(cases, list) or not cases:
        raise ForgeError("Test cases must be a nonempty JSON array.")
    for i, case in enumerate(cases, 1):
        if not isinstance(case, dict):
            raise ForgeError(f"Case {i} must be an object.")
        if not isinstance(case.get("stdout"), str):
            raise ForgeError(f"Case {i} needs a string stdout.")
        if any(not isinstance(case.get(k, ""), str) for k in ("stdin", "name")):
            raise ForgeError(f"Case {i}: name and stdin must be strings.")
        if type(case.get("exit_code", 0)) is not int:
            raise ForgeError(f"Case {i}: exit_code must be an integer.")
        if not isinstance(case.get("args", []), list) or not all(isinstance(v, str) for v in case.get("args", [])):
            raise ForgeError(f"Case {i}: args must be an array of strings.")
    return cases


def run_cases(binary: Path, cases: list[dict], timeout: float, exact: bool) -> list[Result]:
    results = []
    for i, case in enumerate(cases, 1):
        result = execute([str(binary), *case.get("args", [])],
                         name=case.get("name") or f"Case {i}", timeout=timeout,
                         cwd=Path.cwd(), stdin=case.get("stdin", ""))
        expected = case["stdout"]
        actual = result.stdout
        if not exact:
            expected, actual = expected.strip(), actual.strip()
        expected_exit = case.get("exit_code", 0)
        if result.exit_code is not None:
            result.passed = result.exit_code == expected_exit and actual == expected
            if not result.passed:
                result.message = f"Expected exit {expected_exit}, stdout {case['stdout']!r}"
        results.append(result)
    return results


def write_report(path: Path, results: list[Result]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.suffix.lower() == ".json":
        data = {"version": __version__, "passed": all(r.passed for r in results),
                "results": [asdict(r) for r in results]}
        path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    elif path.suffix.lower() == ".html":
        esc = html.escape
        cards = []
        for r in results:
            state = "PASS" if r.passed else "FAIL"
            cards.append(f'<section class="{state.lower()}"><h2>{esc(r.name)} — {state}</h2>'
                         f'<p>{r.duration_ms} ms · exit {r.exit_code}</p>'
                         f'<p>{esc(r.message)}</p><details><summary>Command &amp; output</summary>'
                         f'<pre>{esc(json.dumps(r.command))}\n{esc(r.stdout)}\n{esc(r.stderr)}</pre>'
                         '</details></section>')
        path.write_text('<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" '
                        'content="width=device-width, initial-scale=1"><title>CodeForge report</title>'
                        '<style>body{font:16px system-ui;max-width:960px;margin:40px auto;padding:20px;'
                        'background:#f4f6fb;color:#17243b}section{background:white;border-left:6px solid;'
                        'padding:16px;margin:16px 0;border-radius:8px}section.pass{border-color:#16834e}'
                        'section.fail{border-color:#c33142}pre{white-space:pre-wrap;overflow-wrap:anywhere}'
                        '</style><h1>CodeForge report</h1><p>'
                        f'{sum(r.passed for r in results)}/{len(results)} passed</p>'
                        + "".join(cards) + '</html>', encoding="utf-8")
    else:
        raise ForgeError("Report filename must end in .json or .html.")


def show(results: list[Result], report: str | None) -> int:
    for result in results:
        print(f"[{'PASS' if result.passed else 'FAIL'}] {result.name} ({result.duration_ms} ms)")
        if result.message:
            print(result.message)
        if result.stderr:
            print(result.stderr.rstrip(), file=sys.stderr)
        if not result.passed and result.stdout:
            print(result.stdout.rstrip())
    print(f"{sum(r.passed for r in results)}/{len(results)} passed")
    if report:
        write_report(Path(report), results)
        print(f"Report: {report}")
    return 0 if all(r.passed for r in results) else 1


def positive(value: str) -> float:
    import math
    try:
        number = float(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("must be a positive finite number") from exc
    if not math.isfinite(number) or number <= 0:
        raise argparse.ArgumentTypeError("must be a positive finite number")
    return number


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="codeforge", description=__doc__)
    p.add_argument("--version", action="version", version=__version__)
    sub = p.add_subparsers(dest="action", required=True)
    sub.add_parser("doctor", help="locate supported compilers")
    for action, help_text in [("check", "compiler syntax and warning checks"),
                              ("build", "compile and link"), ("test", "compile and run JSON cases")]:
        s = sub.add_parser(action, help=help_text)
        s.add_argument("sources", nargs="+")
        s.add_argument("--compiler", help="GCC/Clang executable")
        s.add_argument("--std", help="language standard (default: c11 or c++17)")
        s.add_argument("-I", "--include", action="append", default=[])
        s.add_argument("--werror", action="store_true", help="treat warnings as errors")
        s.add_argument("--sanitize", action="store_true", help="enable ASan and UBSan during builds")
        s.add_argument("--build-timeout", type=positive, default=60)
        s.add_argument("--report", help="write .json or .html report")
        if action == "build":
            s.add_argument("-o", "--output", required=True)
        if action == "test":
            s.add_argument("--cases", required=True, help="JSON test definitions")
            s.add_argument("--timeout", type=positive, default=3)
            s.add_argument("--exact", action="store_true", help="compare stdout without trimming whitespace")
    return p


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    try:
        if args.action == "doctor":
            found = False
            for tool in ("gcc", "g++", "clang", "clang++"):
                path = shutil.which(tool)
                print(f"{tool}: {path or 'not found'}")
                found |= path is not None
            return 0 if found else 1
        if args.report:
            report = Path(args.report).resolve()
            protected = {Path(p).resolve() for p in args.sources}
            if args.action == "test":
                protected.add(Path(args.cases).resolve())
            if args.action == "build":
                protected.add(Path(args.output).resolve())
            if report in protected:
                raise ForgeError("Report cannot overwrite a source, test case file or executable.")
            if report.suffix.lower() not in {".json", ".html"}:
                raise ForgeError("Report filename must end in .json or .html.")
        if args.action == "check":
            if args.sanitize:
                raise ForgeError("Sanitizers require build or test, not check.")
            return show([compile_sources(args, Path(), syntax_only=True)], args.report)
        if args.action == "build":
            output = Path(args.output).resolve()
            if output in {Path(p).resolve() for p in args.sources}:
                raise ForgeError("Output cannot overwrite a source file.")
            output.parent.mkdir(parents=True, exist_ok=True)
            # Build into a temporary sibling; preserve an existing binary on failure.
            with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
                staged = Path(tmp) / ("program.exe" if os.name == "nt" else "program")
                result = compile_sources(args, staged)
                if result.passed:
                    staged.replace(output)
                    print(f"Built {output}")
                return show([result], args.report)
        cases = load_cases(Path(args.cases))
        with tempfile.TemporaryDirectory(prefix="codeforge-") as tmp:
            binary = Path(tmp) / ("program.exe" if os.name == "nt" else "program")
            build = compile_sources(args, binary)
            results = [build]
            if build.passed:
                results.extend(run_cases(binary, cases, args.timeout, args.exact))
            return show(results, args.report)
    except (ForgeError, OSError) as exc:
        print(f"codeforge: {exc}", file=sys.stderr)
        return 2
