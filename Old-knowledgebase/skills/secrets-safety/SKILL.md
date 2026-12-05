---
name: secrets-safety
description: "Hemligheter: chmod 600, stat -f %Sp, keychain, openssl rand. Use for token, losenord, .env, audit-logg."
triggers: ["hemlighet", "lösenord", "api-nyckel", "chmod", "keychain", "token"]
allowed-tools: ["shell", "read_file"]
---

# secrets-safety

Everything the shell tool runs is written to `~/.hauhau/logs/audit.jsonl`, and every
tool argument is logged too. **A secret typed into a command is a secret in a log file**
that persists.

## Rules

1. Never print a secret. Read only what is needed:
   `grep -c 'TOKEN' .env` (a count), not `cat .env`.
2. Never pass a secret as an argument. If a value must reach a program, take it from
   the environment or a file: `read -r TOK < .token` inside a script, or
   `op run`/keychain lookups.
3. Do not paste tokens into chat or into a prompt for the model; describe them instead.
4. A file with secrets is `chmod 600` and stays outside the repo. Check with
   `stat -f '%Sp %N' .env` → `-rw-------`.

## Permissions

```
stat -f '%Sp %z %N' file            # -rw-r--r-- 3386 config.toml
chmod 600 file
ls -l@ file                          # extended attributes
```

Anything under `~/.ssh`, `~/.hauhau`, `~/Library/Keychains` is private: read it only when
the task genuinely needs it, and never copy it elsewhere.

## Keychain

```
security find-generic-password -s 'service-name'          # metadata only, no secret
security find-generic-password -s 'service-name' -w       # prints the secret: avoid
```

The `-w` form puts the secret in the scrollback and in the audit log. Prefer letting the
program fetch it itself.

## Generating

```
openssl rand -hex 24        # 48 hex chars, verified here
openssl rand -base64 24
uuidgen
```

Do not invent a password by hand, and do not reuse one from a file you read earlier.

## If something leaked

Say it plainly in one line: what leaked, where it is now (audit log, shell history,
clipboard), and what to rotate. Do not quietly delete evidence - the log is append-only
by design and the user needs to know what to revoke.
