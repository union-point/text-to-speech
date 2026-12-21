import io
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch, Mock
from xml.etree import ElementTree

import azure_tts as cli


class Tests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.enterContext(patch.dict(os.environ, XDG_STATE_HOME=directory.name,
                                     SPEECH_KEY="shell", SPEECH_REGION="shell-region"))
        self.enterContext(patch("sys.stderr", io.StringIO()))
        config = self.root / ".env"
        config.write_text('SPEECH_KEY="dummy"\nSPEECH_REGION=test\n')
        self.enterContext(patch.object(cli, "CONFIG", config))
        self.enterContext(patch.object(cli, "FALLBACK_CONFIG", self.root / "fallback.env"))

    def test_file_precedence_ignores_shell(self):
        cli.FALLBACK_CONFIG.write_text("SPEECH_KEY=other\nSPEECH_REGION=westus\n")
        self.assertEqual(cli.credentials(), ("dummy", "test"))
        cli.CONFIG.unlink()
        self.assertEqual(cli.credentials(), ("other", "westus"))
        cli.FALLBACK_CONFIG.unlink()
        with self.assertRaisesRegex(RuntimeError, "SPEECH_KEY and SPEECH_REGION"):
            cli.credentials()

    def test_invalid_project_file_never_uses_fallback(self):
        cli.FALLBACK_CONFIG.write_text("SPEECH_KEY=other\nSPEECH_REGION=westus\n")
        for content in [b"", b"SPEECH_KEY=local", b"SPEECH_REGION=eastus",
                        b"SPEECH_KEY=local\nSPEECH_REGION=bad region", b"\xff"]:
            with self.subTest(content=content):
                cli.CONFIG.write_bytes(content)
                with self.assertRaisesRegex(RuntimeError, r"project \.env"):
                    cli.credentials()

    def test_markdown_and_ssml(self):
        source = self.root / "input.md"
        source.write_text("# **Բարև** & [այո](https://example.org)։")
        text = cli.read_text(source)
        self.assertEqual(text, "Բարև & այո։")
        root = ElementTree.fromstring(cli.ssml(text, 1.25))
        self.assertEqual(root[0][0].text, text)
        self.assertEqual(root[0][0].get("rate"), "1.25")

    def test_general_markdown(self):
        source = self.root / "guide.MARKDOWN"
        source.write_text("""---
title: metadata
---
# **Plan**
- [First](https://example.org)
  - `nested`
- ![Gray fox](fox.jpg)

> Привет

| City | Area | Detail |
| ---- | ---- | ------ |
| Երևան | 12 m² | A + B = C |

---

```python
print("hello")
```
""")
        self.assertEqual(cli.read_text(source).split(), [
            "Plan", "First", "nested", "Gray", "fox", "Привет",
            "City,", "Area,", "Detail", "Երևան,", "12", "m²,", "A", "+", "B", "=", "C",
            'print("hello")',
        ])

    def test_empty_markdown_and_literal_text(self):
        source = self.root / "empty.md"
        source.write_text("***\n")
        with self.assertRaisesRegex(RuntimeError, "No text"):
            cli.read_text(source)
        source = source.with_suffix(".txt")
        source.write_text("\ufeff# **literal**\x00text")
        self.assertEqual(cli.read_text(source), "# **literal** text")

    def test_auto_language_and_locale(self):
        for text, voice in [
            ("Hello!", "en-US-JennyNeural"),
            ("123", "en-US-JennyNeural"),
            ("Բարև, աշխարհ։", "hy-AM-AnahitNeural"),
            ("Ёж и кот (cat)", "ru-RU-SvetlanaNeural"),
        ]:
            with self.subTest(text=text):
                root = ElementTree.fromstring(cli.plan(text)[0])
                self.assertEqual(root[0].get("name"), voice)
                self.assertEqual(root.get("{http://www.w3.org/XML/1998/namespace}lang"),
                                 voice[:5])

    def test_detect_once_for_all_chunks(self):
        parts = cli.plan("ա" * 2400 + "abc")
        self.assertEqual(len(parts), 2)
        for part in parts:
            self.assertIn("hy-AM-AnahitNeural", part)

    @patch.object(cli, "convert")
    def test_direct_text_and_manual_selection(self, convert):
        with patch("sys.argv", ["tts", "--text", "123 & <4", "-l", "ru", "-v", "dariya"]):
            cli.main()
        parts, path = convert.call_args.args
        self.assertEqual(path, Path("speech.mp3"))
        root = ElementTree.fromstring(parts[0])
        self.assertEqual(root[0].get("name"), "ru-RU-DariyaNeural")
        self.assertEqual(root[0][0].text, "123 & <4")
        self.assertIn("en-US-GuyNeural", cli.plan("Hi", voice="en-US-GuyNeural")[0])

    @patch.object(cli, "credentials")
    def test_offline_commands(self, credentials):
        with patch("sys.argv", ["tts", "--list-voices", "hy"]), patch("sys.stdout", io.StringIO()) as out:
            cli.main()
            self.assertIn("hy-AM-AnahitNeural (default)", out.getvalue())
            self.assertIn("hy-AM-HaykNeural", out.getvalue())
            self.assertNotIn("ru-RU", out.getvalue())
        with patch("sys.argv", ["tts", "--text", "Hello", "--dry-run"]):
            cli.main()
        for args in [[], ["file.txt", "--text", "hi"], ["--text", " "],
                     ["--text", "Hi", "-v", "Anahit"], ["-t", "Hi", "-v", '"<bad>']]:
            with patch("sys.argv", ["tts", *args]), self.assertRaises((SystemExit, RuntimeError)):
                cli.main()
        credentials.assert_not_called()

    def test_budget(self):
        budget = cli.Budget()
        with patch("time.sleep") as sleep:
            budget.check(cli.MONTHLY - 1, True)
            budget.check(1, True)
            sleep.assert_called_once()
            with self.assertRaises(RuntimeError):
                cli.Budget().check(1)

    @patch("time.sleep")
    @patch("http.client.HTTPSConnection")
    def test_join_retry_and_overwrite(self, connection, sleep):
        source = self.root / "book.txt"
        source.write_text("ա" * 4801)
        output = source.with_suffix(".mp3")
        ok = Mock(status=200)
        ok.read.return_value = bytes(48000)
        busy = Mock(status=429)
        busy.getheader.return_value = "7"
        connection.return_value.getresponse.side_effect = [busy, ok, ok, ok]
        with patch("sys.argv", ["azure-tts", str(source)]):
            cli.main()
            with self.assertRaises(SystemExit):
                cli.main()
        sleep.assert_any_call(7)
        self.assertEqual(connection.return_value.request.call_count, 4)
        pcm = subprocess.check_output(["ffmpeg", "-v", "error", "-i", str(output),
                                       "-f", "s16le", "-"])
        self.assertEqual(len(pcm), 3 * 48000)

    @patch("http.client.HTTPSConnection")
    def test_failure_cleanup(self, connection):
        connection.return_value.getresponse.side_effect = OSError("dummy")
        output = self.root / "failed.mp3"
        with self.assertRaisesRegex(RuntimeError, "connection failed") as error:
            cli.convert(["test"], output)
        self.assertNotIn("dummy", str(error.exception))
        self.assertFalse(output.exists())


if __name__ == "__main__":
    unittest.main()
