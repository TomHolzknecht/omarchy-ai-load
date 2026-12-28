"""Run with: python3 -m unittest discover tests"""
import contextlib, io, json, sys, unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import models

GB = 1024 ** 3


def snapshot(procs, apps="", lms="[]", sizes=None, ollama=None):
    def run(*cmd):
        if "--query-gpu=memory.used,memory.total" in cmd:
            return "5000, 12288\n"
        return apps if cmd[0] == "nvidia-smi" else lms
    out = io.StringIO()
    with mock.patch.object(models, "run", run), mock.patch.object(models, "processes", lambda: iter(procs)), \
            mock.patch.object(models, "ram", lambda pid: 100), mock.patch.object(models, "size", lambda p: (sizes or {}).get(p, 0)), \
            mock.patch.object(models, "ollama_models", lambda: ollama), \
            mock.patch.object(models.Path, "exists", lambda self: True), contextlib.redirect_stdout(out):
        models.main()
    return out.getvalue()


class Placement(unittest.TestCase):
    def test_measured_values_of_a_4_gb_model(self):
        size = 4372812000
        self.assertEqual(models.place(4592, size), "gpu")
        self.assertEqual(models.place(2474, size), "split")
        self.assertEqual(models.place(226, size), "cpu")

    def test_small_model_is_not_guessed(self):
        self.assertEqual(models.place(296, 84000000), "unknown")


class Listing(unittest.TestCase):
    server = (7, ["/home/x/.lmstudio/extensions/llama-server", "--model", "/m/big.gguf", "--api-key", "SECRET"])

    def test_voxtype_worker(self):
        proc = (5, ["/usr/lib/voxtype/voxtype-gguf-worker-vulkan", "--engine", "parakeet", "--config-json",
                    json.dumps({"model": "/m/parakeet.gguf", "gguf_backend": "cpu"})])
        model = json.loads(snapshot([proc]))["models"][0]
        self.assertEqual((model["app"], model["name"], model["where"]), ("Voxtype", "parakeet", "cpu"))

    def test_lm_studio_name_and_no_key_in_output(self):
        listed = json.dumps([{"displayName": "Big Model", "sizeBytes": 4 * GB}])
        out = snapshot([self.server, (8, ["/opt/lm-studio"])], "7, 4300\n", listed, {"/m/big.gguf": 4 * GB})
        self.assertNotIn("SECRET", out)
        model = json.loads(out)["models"][0]
        self.assertEqual((model["name"], model["where"]), ("Big Model", "gpu"))

    def test_broken_answers(self):
        self.assertEqual(json.loads(snapshot([(8, ["/opt/lm-studio"])], "x\n", "not json"))["models"], [])

    def test_embedding_helper_memory_goes_to_the_unclear_model(self):
        listed = json.dumps([{"displayName": "Embed", "sizeBytes": 84000000}])
        found = json.loads(snapshot([(9, ["/home/x/.lmstudio/.internal/utils/node"]), (8, ["/opt/lm-studio"])], "9, 296\n", listed))["models"]
        self.assertEqual([(m["name"], m["where"], m["vram"]) for m in found], [("Embed", "unknown", 296)])

    def test_python_is_listed_but_a_browser_is_not(self):
        procs = [(3, ["/usr/bin/python3.14", "main.py"]), (4, ["/usr/lib/chromium/chromium --type=gpu-process"])]
        self.assertEqual([m["app"] for m in json.loads(snapshot(procs, "3, 900\n4, 900\n"))["models"]], ["python3.14"])

    runner = (6, ["/usr/lib/ollama/llama-server", "--model", "/var/lib/ollama/blobs/sha256-ab12", "--port", "4000"])

    def test_ollama_reports_its_own_models(self):
        answer = [{"app": "Ollama", "name": "qwen3:8b", "vram": 3000, "ram": 2000}]
        found = json.loads(snapshot([(5, ["/usr/bin/ollama", "serve"]), self.runner], "6, 3100\n", ollama=answer))["models"]
        self.assertEqual([(m["name"], m["where"]) for m in found], [("qwen3:8b", "split")])

    def test_ollama_without_an_answer_shows_no_checksum(self):
        found = json.loads(snapshot([(5, ["/usr/bin/ollama", "serve"]), self.runner], "6, 3100\n"))["models"]
        self.assertEqual([(m["app"], m["name"]) for m in found], [("Ollama", "")])

    def test_ollama_answer_is_read(self):
        reply = json.dumps({"models": [{"name": "a:1", "size": 5 * GB, "size_vram": 5 * GB}, {"name": "b:1", "size": GB}]}).encode()
        with mock.patch.object(models.urllib.request.OpenerDirector, "open", return_value=io.BytesIO(reply)):
            self.assertEqual([(m["name"], m["vram"], m["ram"]) for m in models.ollama_models()], [("a:1", 5120, 0), ("b:1", 0, 1024)])
        with mock.patch.object(models.urllib.request.OpenerDirector, "open", return_value=io.BytesIO(b"[]")):
            self.assertIsNone(models.ollama_models())


class Languages(unittest.TestCase):
    def test_every_catalog_has_the_same_strings_and_placeholders(self):
        folder = Path(models.__file__).parent / "i18n"
        english = json.loads((folder / "en.json").read_text())
        for file in folder.glob("*.json"):
            catalog = json.loads(file.read_text())
            with self.subTest(file.name):
                self.assertLessEqual(set(english) - {"size", "size.split"}, set(catalog))
                for key, text in catalog.items():
                    for mark in ("%1", "%2", "%3"):
                        self.assertEqual(mark in text, mark in english[key], key)


if __name__ == "__main__":
    unittest.main()
