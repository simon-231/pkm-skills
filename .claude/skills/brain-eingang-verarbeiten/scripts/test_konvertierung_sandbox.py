"""Tests für die macOS-Sandbox-Isolierung und Fail-Closed-Garantien (konvertierung_sandbox)."""

import contextlib
import io
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

import datei_zu_markdown
import import_sync
import konvertierung_sandbox as sandbox


class SandboxUnitTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.source = Path(self.temp.name) / "Test.txt"
        self.source.write_text("Test", encoding="utf-8")
        self.process = Mock(pid=12345, returncode=0)
        self.process.communicate.return_value = ("Test", "")
        self.launcher = Mock()
        self.launcher.return_value.__enter__ = Mock(return_value=self.process)
        self.launcher.return_value.__exit__ = Mock(return_value=False)

    def launch(self):
        with patch.object(sandbox, "sandbox_command", return_value=["sandbox-exec"]), \
             patch.object(sandbox.subprocess, "Popen", self.launcher):
            return sandbox.convert_file(self.source)

    def test_isolierte_umgebung_und_venv_vorrang(self):
        with patch.dict(os.environ, {"SANDBOX_TEST_SECRET": "synthetic", "PYTHONPATH": "/untrusted"}):
            self.assertEqual(self.launch(), "Test")
        options = self.launcher.call_args.kwargs
        self.assertNotIn("SANDBOX_TEST_SECRET", options["env"])
        self.assertNotIn("PYTHONPATH", options["env"])
        self.assertEqual(options["cwd"], "/")
        self.assertTrue(options["start_new_session"])
        self.assertEqual(options["stdin"], subprocess.DEVNULL)

        root = Path(self.temp.name) / "repo"
        venv_bin = root / ".venv" / "bin"
        venv_bin.mkdir(parents=True)
        (venv_bin / "python").symlink_to(sys.executable)
        with patch.object(sandbox, "REPO_ROOT", root), patch.object(sandbox.sys, "executable", "/usr/bin/python3"):
            executable, _ = sandbox._worker_python()
        self.assertEqual(executable, (venv_bin / "python").absolute())

    def test_fail_closed_und_explizite_freigabe_bei_fehlender_sandbox(self):
        with patch.object(sandbox, "SANDBOX_EXEC", Path(self.temp.name) / "missing"):
            with self.assertRaisesRegex(sandbox.SandboxUnavailable, "nicht verfügbar"):
                sandbox.sandbox_command(self.source)
        with patch.object(sandbox.sys, "platform", "win32"):
            with self.assertRaisesRegex(sandbox.SandboxUnavailable, "nicht verfügbar"):
                sandbox.sandbox_command(self.source)

        # Ohne Freigabe geschlossen; mit Freigabe lokal; Fehler IN der Sandbox fällt niemals zurück
        missing = sandbox.SandboxUnavailable("nicht verfügbar")
        with patch.object(sandbox, "sandbox_command", side_effect=missing), \
             patch.object(sandbox.sys, "stdin", Mock(isatty=Mock(return_value=False))), \
             patch.object(sandbox.sys, "stderr", Mock(isatty=Mock(return_value=False))), \
             patch.object(import_sync, "_convert_local", return_value="lokal") as local:
            with patch.object(sandbox, "_lokal_erlaubt", None):
                with self.assertRaisesRegex(sandbox.SandboxUnavailable, sandbox.LOKAL_OPTION):
                    sandbox.convert_file(self.source)
            local.assert_not_called()
            with patch.object(sandbox, "_lokal_erlaubt", True):
                self.assertEqual(sandbox.convert_file(self.source), "lokal")
            local.assert_called_once()

        self.process.returncode = 2
        self.process.communicate.return_value = ("", "synthetic failure")
        output = self.source.parent / "output.md"
        with patch.object(sandbox, "_lokal_erlaubt", True), \
             patch.object(import_sync, "_convert_local") as local:
            with self.assertRaisesRegex(sandbox.SandboxError, "synthetic failure"):
                self.launch()
            local.assert_not_called()
        with patch.object(sandbox, "convert_file", side_effect=sandbox.SandboxError("gesperrt")), \
             contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(datei_zu_markdown.main([str(self.source), "-o", str(output)]), 2)
        self.assertFalse(output.exists())

    def test_timeout_leere_ausgabe_und_symlinks_werden_abgelehnt(self):
        self.process.communicate.return_value = (" \n", "")
        with self.assertRaisesRegex(sandbox.SandboxError, "keinen Text"):
            self.launch()

        self.process.communicate.side_effect = [
            subprocess.TimeoutExpired("worker", sandbox.TIMEOUT_SECONDS), ("", ""),
        ]
        with patch.object(sandbox.os, "killpg") as kill:
            with self.assertRaisesRegex(sandbox.SandboxError, "Sekunden abgebrochen"):
                self.launch()
        kill.assert_called_once_with(12345, signal.SIGKILL)

        link = self.source.with_suffix(".link")
        link.symlink_to(self.source)
        for path in (link, self.source.parent):
            with self.assertRaisesRegex(sandbox.SandboxError, "reguläre Datei"):
                sandbox.convert_file(path)

    def test_webimport_html_nutzt_stdin_und_validiert_json(self):
        self.process.communicate.return_value = ('{"titel": "T", "text": "Text"}', "")
        with patch.object(sandbox, "sandbox_command", return_value=["sandbox-exec"]) as command, \
             patch.object(sandbox.subprocess, "Popen", self.launcher):
            self.assertEqual(sandbox.convert_webimport_html("<html>Ä</html>", "https://example.invalid/a"), ("T", "Text"))
        command.assert_called_once_with(None, read_dirs=(sandbox.WEBIMPORT_SCRIPTS,))
        self.assertEqual(self.launcher.call_args.kwargs["stdin"], subprocess.PIPE)

        for body in ("kein JSON", '{"titel": "T"}'):
            self.process.communicate.return_value = (body, "")
            with patch.object(sandbox, "sandbox_command", return_value=["sandbox-exec"]), \
                 patch.object(sandbox.subprocess, "Popen", self.launcher):
                with self.assertRaisesRegex(sandbox.SandboxError, "kein gültiges Ergebnis"):
                    sandbox.convert_webimport_html("<html></html>")


@unittest.skipUnless(sys.platform == "darwin" and sandbox.SANDBOX_EXEC.is_file(), "macOS-Sandbox nötig")
class SandboxIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def test_input_readable_but_sibling_ssh_canary_network_writes_and_shell_denied(self):
        source = self.root / "input.txt"
        source.write_text("synthetic input", encoding="utf-8")
        canary = self.root / "fake-home" / ".ssh" / "canary"
        canary.parent.mkdir(parents=True)
        canary.write_text("synthetic canary", encoding="utf-8")
        sibling = self.root / "sibling.txt"
        sibling.write_text("synthetic sibling", encoding="utf-8")
        output = self.root / "must-not-exist.txt"
        probe = """
import errno, json, os, pathlib, socket, subprocess, sys
def denied(action):
    try:
        action()
    except OSError as error:
        if error.errno not in (errno.EPERM, errno.EACCES):
            raise
        return True
    return False
def network():
    with socket.socket() as connection:
        connection.settimeout(1)
        connection.connect(("127.0.0.1", 9))
source, canary, sibling, output = map(pathlib.Path, sys.argv[1:])
print(json.dumps({
    "input": source.read_text() == "synthetic input",
    "canary_denied": denied(canary.read_bytes),
    "sibling_denied": denied(sibling.read_bytes),
    "input_write_denied": denied(lambda: source.write_text("modified")),
    "other_write_denied": denied(lambda: output.write_text("modified")),
    "network_denied": denied(network),
    "shell_denied": denied(lambda: subprocess.run(["/bin/sh", "-c", "exit 0"], check=True)),
    "environment_clean": "SANDBOX_TEST_SECRET" not in os.environ,
}))
"""
        result = subprocess.run(
            sandbox.sandbox_command(source) + [
                "-c", probe, str(source), str(canary), str(sibling), str(output),
            ],
            capture_output=True, text=True, encoding="utf-8", timeout=15, cwd="/",
            env={"PATH": "/usr/bin:/bin", "LANG": "en_US.UTF-8"},
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        results = json.loads(result.stdout)
        self.assertTrue(all(results.values()), results)
        self.assertFalse(output.exists())

    def test_echte_konvertierung_und_pfad_escaping_in_sandbox(self):
        from openpyxl import Workbook

        wb = Workbook()
        wb.active.title = "Status"
        wb.active.append(["Name", "Status"])
        wb.active.append(["Praxis-Workshop", float("nan")])
        xlsx = self.root / "Status.xlsx"
        wb.save(xlsx)
        wb.close()
        converted = import_sync.convert(xlsx)
        self.assertIn("Praxis-Workshop", converted)
        self.assertNotIn("NaN", converted)

        unusual = self.root / 'Datei " (param)\n.txt'
        unusual.write_text("Synthetic path test", encoding="utf-8")
        self.assertIn("Synthetic path test", import_sync.convert(unusual))


if __name__ == "__main__":
    unittest.main()
