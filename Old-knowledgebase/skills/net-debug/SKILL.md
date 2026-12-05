---
name: net-debug
description: "Natverk och portar: lsof, nc -z, curl -m, dig, traceroute. Use for connection refused, port upptagen, DNS."
triggers: ["port", "lsof", "dns", "dig", "nätverk", "curl"]
allowed-tools: ["shell", "read_file"]
---

# net-debug

Order of checks, cheapest first. Stop at the first one that explains it.

## 1. Is anything listening (local)

```
lsof -nP -iTCP:8080 -sTCP:LISTEN
lsof -nP -iTCP -sTCP:LISTEN | head -12
```

On this Mac: `rapportd` 53311, ControlCenter 5000/7000, `llama-server` 127.0.0.1:8080.

## 2. Does it answer

```
nc -z -G 1 127.0.0.1 8080 && echo open
curl -sS -m 3 -o /dev/null -w 'http=%{http_code} time=%{time_total}\n' http://127.0.0.1:8080/health
curl -sS -m 5 -v https://example.com 2>&1 | grep -E '^(\*|< HTTP)' | head -10
```

`-m` (a timeout) is mandatory in agent work: without it a dead host hangs the turn.
`-w` gives one line you can quote instead of the whole body.

## 3. Does the name resolve / route

```
dig +short example.com
nslookup example.com
scutil --dns | grep -m2 nameserver     # 192.168.1.1 here
traceroute -n -m 8 example.com
```

## 4. Is the interface the one you think

```
networksetup -getairportnetwork en0    # "You are not associated with an AirPort network" = WiFi off
ifconfig en0 | grep -E 'inet |status'
route -n get default | grep -E 'gateway|interface'
```

## macOS firewall and sharing

```
sudo /usr/libexec/ApplicationFirewall/socketfilterfw --getglobalstate   # needs sudo, ask first
sudo lsof -nP -iTCP:22 -sTCP:LISTEN
```

## Reading failures

| Message | Means |
|---|---|
| `Connection refused` | nothing listens on that port - step 1 |
| `Operation timed out` | filtered or wrong host, not an app bug |
| `Could not resolve host` | DNS - step 3 |
| `curl: (7) Failed to connect` | local vs remote confusion: check the bind address (`*` vs `127.0.0.1`) |

A service bound to `127.0.0.1` is not reachable from another device, however healthy
`curl` looks on this one.
