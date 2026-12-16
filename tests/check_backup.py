"""Run the packaged age backup against disposable fixtures in a private PTY."""
import os
from pathlib import Path
import pty
import secrets
import select
import signal
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "nixos/aurora-apps"))
from aurora import login


def exercise(tool, home):
    keys = home / ".local/share/keyrings"
    keys.mkdir(parents=True, mode=0o700)
    for name in ("login.keyring", "Default_Keyring.keyring", "default", "user.keystore"):
        (keys/name).write_bytes(os.urandom(512))
    token = secrets.token_hex(20).encode() + b"\n"
    pid, master = pty.fork()
    if pid == 0:
        os.execve(tool, [tool], dict(os.environ, HOME=str(home)))
    deadline = time.monotonic() + 30
    output = b""
    prompts = 0
    try:
        while time.monotonic() < deadline:
            if not select.select([master], [], [], 1)[0]:
                continue
            try:
                chunk = os.read(master, 4096)
            except OSError:
                break
            if not chunk:
                break
            output += chunk
            if b":" in output and prompts < 3:
                prompts += 1
                os.write(master, token)
                output = b""
        else:
            os.kill(pid, signal.SIGKILL)
            raise RuntimeError("Fixture backup timed out")
    finally:
        os.close(master)
        _, status = os.waitpid(pid, 0)
    assert status == 0 and prompts == 3, (status, prompts)
    login.BACKUPS = home / ".local/state/poppyos/keyring-backups"
    assert login.verified_backup()
    archive = next(login.BACKUPS.glob("backup.*/keyrings.tar.age"))
    assert archive.read_bytes().startswith(b"age-encryption.org/v1")
    archive.write_bytes(b"damaged")
    assert not login.verified_backup()
    print("Encrypted fixture round-trip and damaged archive detection passed.")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        exercise(sys.argv[1], Path(tmp))
