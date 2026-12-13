"""SSH access to the rented machine. The key is a dedicated one (created by `gpuhop init`, never your own),
the known_hosts file is thrown away for every new instance, and nothing but the public key ever goes to Vast."""
import shlex

from . import config
from .util import run

ENGINE_PORT = 21435   # llama-server, inside the rented machine
FACADE_PORT = 21434   # nginx in front of it (activity log), what the local tunnel points at


def hardening_options():
    """Options for every connection to the rented machine. Your own ~/.ssh/config may say `ForwardAgent yes` for every host:
    that must never reach a machine we do not trust."""
    return ["-o", "BatchMode=yes", "-o", "IdentitiesOnly=yes", "-o", "IdentityAgent=none", "-o", "ForwardAgent=no",
            "-o", "ForwardX11=no", "-o", "PasswordAuthentication=no", "-o", "KbdInteractiveAuthentication=no"]


class Remote:
    def __init__(self, ip, port):
        self.ip, self.port = ip, int(port)

    def base(self):
        return ["ssh", "-q", "-i", str(config.ssh_key_file()), "-p", str(self.port), *hardening_options(),
                "-o", f"UserKnownHostsFile={config.known_hosts_file()}",
                "-o", "StrictHostKeyChecking=accept-new", "-o", "ConnectTimeout=10", f"root@{self.ip}"]

    def run(self, command, *, stdin=None, timeout=60):
        """Run one command (a string for the remote shell). Returns (rc, stdout, stderr)."""
        return run([*self.base(), command], input=stdin, timeout=timeout)

    def script(self, text, env=None, timeout=90):
        """Run a multi-line script through `bash -s`. `env` values are quoted, never interpolated raw."""
        head = "".join(f"export {k}={shlex.quote(str(v))}\n" for k, v in (env or {}).items())
        return run([*self.base(), "bash -s"], input=head + text, timeout=timeout)

    def alive(self):
        return self.run("true", timeout=20)[0] == 0
