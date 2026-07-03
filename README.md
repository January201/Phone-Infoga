# PhoneInfoga installer

A small installer script that downloads the latest [PhoneInfoga](https://github.com/sundowndev/phoneinfoga)
release binary and drops it on your `$PATH`.

PhoneInfoga is an OSINT framework for scanning international phone numbers — it
checks number validity, gathers carrier / country / line-type information, and
helps pivot to public footprints (search engines, reputation reports, etc.).

> This repo only ships the installer. The tool itself lives upstream at
> [`sundowndev/phoneinfoga`](https://github.com/sundowndev/phoneinfoga).
> The previous Python version (v1) is no longer maintained — this installer
> fetches the current Go-based v2 release.

## Supported platforms

- Linux (x86_64, arm64, armv6, i386)
- macOS (x86_64, arm64)
- Termux on Android (arm64, armv6)

## Install

```bash
bash <(curl -fsSL https://raw.githubusercontent.com/january201/phone-infoga/master/phoneinfoga.sh)
```

Or clone and run locally:

```bash
git clone https://github.com/january201/phone-infoga.git
cd phone-infoga
bash phoneinfoga.sh
```

### Options

| Variable                  | Purpose                                                  |
|---------------------------|----------------------------------------------------------|
| `PHONEINFOGA_VERSION`     | Pin a specific release tag (e.g. `v2.11.0`). Default: `latest`. |
| `PHONEINFOGA_PREFIX`      | Install under `<prefix>/bin` instead of the default.     |
| `PHONEINFOGA_COLOR`       | `auto` (default) · `rainbow` · `neon` · `mono`/`off`.    |
| `PHONEINFOGA_NO_BANNER`   | Set to `1` to skip the ASCII banner.                     |
| `NO_COLOR`                | Standard opt-out — disables all color output.            |
| `GITHUB_TOKEN`            | Optional, used to avoid rate-limiting on the GitHub API. |

The installer auto-detects terminal capability: truecolor terminals get the
rainbow gradient banner with cycling log accents and an animated spinner;
256-color terminals fall back to a neon palette; non-TTYs and `NO_COLOR`
environments get plain text.

Examples:

```bash
PHONEINFOGA_VERSION=v2.11.0 bash phoneinfoga.sh
PHONEINFOGA_PREFIX="$HOME/.local" bash phoneinfoga.sh
```

## Default install location

| Environment              | Path                  |
|--------------------------|-----------------------|
| Termux                   | `$PREFIX/bin`         |
| Linux/macOS (root)       | `/usr/local/bin`      |
| Linux/macOS (non-root)   | `$HOME/.local/bin`    |

Make sure the chosen directory is on your `$PATH`.

## Requirements

- `curl`
- `tar`
- Either `jq` *or* `python3` (used to parse the GitHub release manifest)
- Optional: [Ollama](https://ollama.com) + `ollama pull hermes3`, needed only
  for the `ai` subcommand (see [AI-assisted help](#ai-assisted-help)).
  `python3` is additionally required for `ai gui`.

The script does **not** install Python, pip, or any v1-era dependencies — the
upstream binary is self-contained.

## Usage

After installation:

```bash
phoneinfoga version
phoneinfoga scan -n "+33 1 23 45 67 89"
phoneinfoga serve   # web UI on :5000
```

See the [upstream documentation](https://sundowndev.github.io/phoneinfoga/)
for the full command reference.

## AI-assisted help

Ask the installer questions about installing or using PhoneInfoga, answered
by a **local** AI model — nothing leaves your machine except requests to
`localhost` (or a host you point it at). It works in three ways:

- **Dynamic context retrieval** — before answering, the assistant keyword-scores
  sections of this README against your question and pulls in only what's
  relevant, plus live facts about your machine (OS, arch, which tools are
  installed, where the binary would be installed).
- **Chain-of-verification** — the model's first answer comes with a short list
  of concrete claims it relied on (e.g. "jq is available"). The script actually
  checks each claim on your machine, then asks the model to produce a
  corrected, confirmed final answer based on the real results.
- **Automatic failure diagnosis** — if the install itself fails, the assistant
  (only if a local Ollama server is already running) automatically explains
  the failure and suggests a fix. Disable with `PHONEINFOGA_AI_AUTODIAG=0`.

### Prerequisites

- [Ollama](https://ollama.com) installed and running (`ollama serve`)
- The model pulled: `ollama pull hermes3`
- The web GUI additionally needs `python3` (standard library only, no extra
  packages)

### Usage

```bash
phoneinfoga.sh ai "why am I getting permission denied?"
phoneinfoga.sh ai                 # interactive REPL
phoneinfoga.sh ai gui             # open the AI assistant web GUI
phoneinfoga.sh ai gui 9000        # use a specific port (default 8765)
```

### Options

| Variable                   | Purpose                                                   |
|-----------------------------|-----------------------------------------------------------|
| `PHONEINFOGA_AI_HOST`       | Ollama server URL. Default: `http://localhost:11434`.     |
| `PHONEINFOGA_AI_MODEL`      | Ollama model tag. Default: `hermes3`.                     |
| `PHONEINFOGA_AI_TIMEOUT`    | Seconds allowed per model call. Default: `120`.           |
| `PHONEINFOGA_AI_AUTODIAG`   | Set to `0` to disable automatic failure diagnosis.        |

### Limitations

- Never executes any command the model suggests — verification only checks a
  fixed set of simple local facts (tool availability, file/dir existence,
  writability, `$PATH` membership).
- The REPL needs a real terminal; pass your question as an argument instead
  when scripting or piping the installer (`bash <(curl ...) ai "question"`
  works; `curl ... | bash -s -- ai` for the REPL does not, since piping
  consumes stdin).
- The web GUI binds to `127.0.0.1` only and has no authentication — anyone
  with local shell access on your machine can reach it while it's running.
- The web GUI needs to re-invoke the script from a file; if you started it
  via `bash <(curl ...)`, save the script to disk first and run
  `bash phoneinfoga.sh ai gui` from there instead.

## License

The installer in this repository is provided as-is. PhoneInfoga itself is
licensed by its upstream authors — see the upstream repository for details.

## Disclaimer

This tool is intended for authorized OSINT, security research, and educational
use. The maintainers are not responsible for misuse.
