import fcntl
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).parents[2] / "scripts" / "deploy.sh"
STUBS = {
    "docker": 'echo "docker $*" >> "$CALLS"\n[ "$2" != "$FAIL" ] || exit 1\n'
              'case "$*" in *--services) printf "api\\nproxy\\nfrontend\\n";; *json) echo \'{"name": "nomos"}\';; esac',
    "npm": '[ "$1" != "$FAIL" ] || exit 1; [ "$1" != run ] || { mkdir -p dist.new; echo novo > dist.new/index.html; }',
    "curl": '[ "$FAIL" != curl ]',
}


class DeployTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name)
        self.source, self.server, self.calls = root / "source", root / "server", root / "calls"
        (root / "bin").mkdir()
        for name, body in STUBS.items():
            stub = root / "bin" / name
            stub.write_text(f"#!/bin/sh\n{body}\n")
            stub.chmod(0o755)
        self.env = {**os.environ, "PATH": f"{root / 'bin'}:{os.environ['PATH']}", "CALLS": str(self.calls), "FAIL": ""}
        self.git(root, "init", "-q", "-b", "main", str(self.source))
        (self.source / "scripts").mkdir()
        (self.source / "scripts" / "deploy.sh").write_bytes(SCRIPT.read_bytes())
        self.old = self.commit("um")
        self.git(root, "clone", "-q", str(self.source), str(self.server))
        # O commit publicado muda o próprio script, que está em execução durante a atualização.
        (self.source / "scripts" / "deploy.sh").write_text("#!/bin/sh\n" + "exit 99\n" * 2000)
        self.new = self.commit("dois")
        self.index = self.server / "frontend" / "dist" / "index.html"
        self.index.parent.mkdir(parents=True)
        self.index.write_text("velho\n")

    def git(self, cwd, *args):
        return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.org", *args],
                              cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()

    def commit(self, text):
        (self.source / "version").write_text(text)
        self.git(self.source, "add", "-A")
        self.git(self.source, "commit", "-q", "-m", text)
        return self.git(self.source, "rev-parse", "HEAD")

    def deploy(self, command, fail=""):
        return subprocess.run(["bash", str(self.server / "scripts" / "deploy.sh")], capture_output=True, text=True,
                              env={**self.env, "SSH_ORIGINAL_COMMAND": command, "FAIL": fail})

    def use_real_script(self):
        (self.server / "scripts" / "deploy.sh").write_bytes(SCRIPT.read_bytes())

    def head(self):
        return self.git(self.server, "rev-parse", "HEAD")

    def test_publishes_then_ignores_older_commit(self):
        done = self.deploy(self.new)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertEqual((self.head(), self.index.read_text()), (self.new, "novo\n"))
        self.assertIn("docker compose up -d --no-build api proxy\n", self.calls.read_text())
        self.calls.unlink()
        self.use_real_script()
        self.assertEqual(self.deploy(self.old).returncode, 0)
        self.assertEqual(self.head(), self.new)
        self.assertFalse(self.calls.exists())

    def test_failure_keeps_published_frontend(self):
        for fail in ("build", "run", "exec", "up", "curl"):
            with self.subTest(fail=fail):
                self.use_real_script()
                self.assertNotEqual(self.deploy(self.new, fail).returncode, 0)
                self.assertEqual(self.index.read_text(), "velho\n")
                # Sem compilação ou sem cópia do banco, nada do que está no ar é recriado.
                self.assertEqual("compose up" in self.calls.read_text(), fail in ("up", "curl"))
                self.calls.unlink()

    def test_same_commit_can_be_published_again_after_a_failure(self):
        self.assertNotEqual(self.deploy(self.new, "curl").returncode, 0)
        self.use_real_script()
        self.assertEqual(self.deploy(self.new).returncode, 0)
        self.assertEqual(self.index.read_text(), "novo\n")

    def test_failed_cleanup_does_not_fail_the_deploy(self):
        self.assertEqual(self.deploy(self.new, "prune").returncode, 0)
        self.assertEqual(self.index.read_text(), "novo\n")

    def test_refuses_a_second_deploy_at_the_same_time(self):
        with (self.server / ".git" / "deploy.lock").open("w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            self.assertNotEqual(self.deploy(self.new).returncode, 0)
        self.assertEqual(self.head(), self.old)

    def test_rejects_anything_but_a_commit_of_main(self):
        self.git(self.source, "checkout", "-q", "-b", "outra")
        for command in ("", "main", f"{self.new}; id", self.commit("fora da main")):
            with self.subTest(command=command):
                self.assertNotEqual(self.deploy(command).returncode, 0)
                self.assertEqual(self.head(), self.old)
                self.assertFalse(self.calls.exists())


if __name__ == "__main__":
    unittest.main()
