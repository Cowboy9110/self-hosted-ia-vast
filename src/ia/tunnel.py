"""The tunnel: model server on the rented machine -> 127.0.0.1:<local_port> here (never exposed to the network).
One ssh process with a control socket, so it can be checked, restarted and stopped cleanly."""
import os
import socket

from . import config
from .remote import FACADE_PORT, hardening_options
from .util import IaError, _, run


def _ctl():
    return str(config.state_dir() / "tunnel.sock")


def _opts(port):
    return ["-i", str(config.ssh_key_file()), "-p", str(port), *hardening_options(),
            "-o", f"UserKnownHostsFile={config.known_hosts_file()}", "-o", "StrictHostKeyChecking=yes",
            "-o", "ServerAliveInterval=30", "-o", "ServerAliveCountMax=3", "-o", "ExitOnForwardFailure=yes"]


def port_free(port):
    with socket.socket() as s:
        return s.connect_ex(("127.0.0.1", port)) != 0


def is_up():
    return run(["ssh", "-S", _ctl(), "-O", "check", "x"], timeout=10)[0] == 0


def stop():
    if is_up():
        run(["ssh", "-S", _ctl(), "-O", "exit", "x"], timeout=10)


def start(ip, ssh_port, local_port):
    stop()
    if os.path.exists(_ctl()):   # left by a crash or a power cut: ssh would then open the tunnel without any control
        os.remove(_ctl())
    if not port_free(local_port):
        raise IaError(_(f"Local port {local_port} is already in use. Change `local_port` in the config or stop the other program.",
                            f"Le port local {local_port} est déjà utilisé. Change `local_port` dans la config ou arrête l'autre programme."))
    rc, out, err = run(["ssh", "-f", "-N", "-M", "-S", _ctl(), *_opts(ssh_port),
                        "-L", f"127.0.0.1:{local_port}:127.0.0.1:{FACADE_PORT}", f"root@{ip}"], timeout=40)
    if rc != 0:
        raise IaError(_("Could not open the tunnel: ", "Impossible d'ouvrir le tunnel : ") + err.strip()[:200])
