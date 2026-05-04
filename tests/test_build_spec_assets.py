import os
import unittest


class BuildSpecAssetTests(unittest.TestCase):
    def test_includes_runtime_icon_and_logo(self):
        captured = {}

        class DummyAnalysis:
            def __init__(self, *args, **kwargs):
                captured["scripts"] = args[0] if args else []
                captured["datas"] = kwargs.get("datas", [])
                self.pure = []
                self.scripts = []
                self.binaries = []
                self.datas = kwargs.get("datas", [])

        spec_globals = {
            "Analysis": DummyAnalysis,
            "PYZ": lambda pure: pure,
            "EXE": lambda *args, **kwargs: object(),
            "COLLECT": lambda *args, **kwargs: object(),
        }
        spec_path = os.path.join(os.getcwd(), "build.spec")
        with open(spec_path, "r", encoding="utf-8") as file_obj:
            spec_code = compile(file_obj.read(), spec_path, "exec")

        exec(spec_code, spec_globals)

        self.assertEqual(["app.py"], captured["scripts"])
        self.assertIn(("paogay.ico", "."), captured["datas"])
        self.assertIn(("logo_48.png", "."), captured["datas"])


if __name__ == "__main__":
    unittest.main()
