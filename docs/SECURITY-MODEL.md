# Security model

**Assumption: the rented machine is hostile.** Its owner, other tenants of the host, or software on it may read or alter
anything on it. gpuhop is built so that this costs you little.

## What the rented machine receives

* The **public** half of a dedicated SSH key (through your Vast.ai account), never a private key. The key is created by
  `gpuhop init`, used for nothing else, and is not your personal key.
* A start-up script containing public model URLs and their checksums. **No API key, no token, no password.**
* Your prompts and the model's answers, in clear, because the model runs there. **This cannot be avoided** without
  confidential-computing hardware. Treat the rented machine like a shared server: do not send secrets.

## What gpuhop does about it

| Risk | Measure |
|---|---|
| The machine lies in the verification output | Output parsed with a strict grammar (`^[a-z_]+=[A-Za-z0-9 ._:/+-]*$`), never evaluated by a shell, never used as a file name or command. Tested with hostile payloads. |
| Agent forwarding / password prompts | Every SSH connection uses `ForwardAgent=no`, `IdentityAgent=none`, `IdentitiesOnly=yes`, `BatchMode=yes`, `PasswordAuthentication=no`. A fresh `known_hosts` per instance. |
| Someone on your network reaches the model | The tunnel and the model server bind to `127.0.0.1` only. gpuhop never opens a port. |
| A poisoned model download | URLs pinned to a commit, sha256 verified by `aria2c --check-integrity`, over HTTPS. |
| The machine keeps your data after you leave | The instance is destroyed (not stopped). Vast.ai's own guarantees about erasing disks apply; do not assume more. Request bodies and query strings are never logged by gpuhop's facade (method and path only). |
| Secrets on your side | `api_key` file created with mode 600 and refused if it is made more permissive. The key reaches the Vast CLI through its environment, never the command line. |
| Telemetry | gpuhop sends none. The Vast CLI puts the name of an AI coding tool in its User-Agent when it detects one (via environment variables); gpuhop removes those variables from the CLI's environment. Hugging Face and GitHub see the downloads (the machine fetches the files, not your computer). |

## Money guard-rails (they protect your wallet, not your secrets)

Only instances labelled `gpuhop-*` are ever managed (your other Vast.ai instances are never counted, stopped or destroyed; `gpuhop down --all` is the explicit exception) · hard hourly cap · one instance at a time · at most 2 machines per `up` · failed or interrupted start (Ctrl-C, closed terminal, killed process) ⇒ instance destroyed, and the destruction is checked in Vast's list: if it cannot be confirmed, gpuhop says so, rents nothing else and keeps trying ·
`max_session_hours` ⇒ destroyed whatever happens · idle ⇒ destroyed · silent machine ⇒ destroyed.
They are best effort: a crashed laptop cannot run the guard. On a server, use `gpuhop install-timer`.

## Reporting a vulnerability

Found a vulnerability? Open a private security advisory on the GitHub repository (Security tab).
