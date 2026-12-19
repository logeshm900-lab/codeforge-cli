import contextlib
import io
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest

from codeforge.cli import ForgeError, Result, choose_compiler, execute, load_cases, main, run_cases, write_report

ROOT = Path(__file__).resolve().parents[1]


class CoreTests(unittest.TestCase):
    def test_mixed_languages(self):
        with self.assertRaises(ForgeError):
            choose_compiler([Path("a.c"), Path("b.cpp")], None)

    def test_bad_extension(self):
        with self.assertRaises(ForgeError):
            choose_compiler([Path("a.py")], None)

    def test_timeout(self):
        result = execute([sys.executable, "-c", "import time;time.sleep(2)"], name="slow",
                         timeout=.1, cwd=ROOT)
        self.assertFalse(result.passed)
        self.assertIn("Timed out", result.message)

    def test_cases_validation(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"cases.json"
            for invalid in [[], {}, [None], [{"stdout": 42}], [{"stdout":"", "args":[1]}],
                            [{"stdout":"", "exit_code":True}]]:
                path.write_text(json.dumps(invalid))
                with self.assertRaises(ForgeError):
                    load_cases(path)

    def test_report_escapes_html(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"report.html"
            write_report(path,[Result("<script>",True,1,stdout="<img>")])
            text=path.read_text()
            self.assertIn("&lt;script&gt;",text)
            self.assertIn("&lt;img&gt;",text)
            self.assertNotIn("<script>",text)

    def test_json_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"report.json"
            write_report(path,[Result("error",False,1)])
            self.assertFalse(json.loads(path.read_text())["passed"])

    def test_missing_source(self):
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(main(["check","missing.cpp"]),2)

    def test_report_overwrite_guard(self):
        source = ROOT/"examples/hello.c"
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(main(["check", str(source), "--report", str(source)]),2)

    def test_output_overwrite_guard(self):
        source = ROOT/"examples/hello.c"
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(main(["build", str(source), "-o", str(source)]),2)


@unittest.skipUnless(shutil.which("g++") or shutil.which("clang++"), "C++ compiler required")
class IntegrationTests(unittest.TestCase):
    def test_example_cases(self):
        with tempfile.TemporaryDirectory() as tmp:
            report=Path(tmp)/"report.json"
            self.assertEqual(main(["test",str(ROOT/"examples/sum.cpp"),
                                   "--cases",str(ROOT/"examples/cases.json"),"--report",str(report)]),0)
            self.assertEqual(len(json.loads(report.read_text())["results"]),5)

    def test_wrong_output_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            cases=Path(tmp)/"cases.json"
            cases.write_text(json.dumps([{"stdout":"incorrect","stdin":"2 3"}]))
            self.assertEqual(main(["test",str(ROOT/"examples/sum.cpp"),"--cases",str(cases)]),1)

    def test_compile_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            source=Path(tmp)/"bad.cpp"
            source.write_text("int main() { syntax error }")
            self.assertEqual(main(["check",str(source)]),1)

    def test_build(self):
        with tempfile.TemporaryDirectory() as tmp:
            binary=Path(tmp)/("sum.exe" if os.name=="nt" else "sum")
            self.assertEqual(main(["build",str(ROOT/"examples/sum.cpp"),"-o",str(binary)]),0)
            self.assertTrue(binary.is_file())
            results=run_cases(binary,[{"stdin":"1 2","stdout":"3\n"}],2,True)
            self.assertTrue(results[0].passed)


if __name__ == "__main__":
    unittest.main()
