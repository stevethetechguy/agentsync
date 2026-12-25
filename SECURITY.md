# Security policy

## Reporting a vulnerability

Please report it privately, not in a public issue or pull request:

1. Open the [Security tab](https://github.com/stevethetechguy/asink-cli/security) of this repository.
2. Choose **Report a vulnerability**.

Only you and the maintainer can see the report.

Please include:

- What an attacker could do, and what they need first, such as a cloned repository you open.
- The steps to reproduce it, with the smallest example you can make.
- Your version of asink (`asink --version`), your system, and the AI tool and its version, if one is involved.

Leave out real keys, tokens and private files. If one is already exposed, replace it first.

## Supported versions

Only the newest release gets security fixes. `asink upgrade` installs it. On Windows, it gives you the command that does, but in 0.19.0 and earlier it breaks asink there, so [upgrade this way](docs/install.md#on-windows) instead.

## What counts

[THREAT-MODEL.md](THREAT-MODEL.md) says what asink protects against, and which risks are known and accepted. If you're not sure, report it privately.
