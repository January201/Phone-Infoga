#!/usr/bin/env bash
#
# PhoneInfoga installer
#
# Downloads the latest PhoneInfoga release binary from
# https://github.com/sundowndev/phoneinfoga and installs it on
# Linux, macOS, or Termux (Android).
#
# Usage:
#   bash phoneinfoga.sh                # install latest
#   PHONEINFOGA_VERSION=v2.11.0 bash phoneinfoga.sh   # pin a version
#   PHONEINFOGA_PREFIX=$HOME/.local bash phoneinfoga.sh
#   bash phoneinfoga.sh ai "why am I getting permission denied"
#   bash phoneinfoga.sh ai             # interactive help REPL
#
# The `ai` subcommand answers install/usage questions using a local Ollama
# server (see PHONEINFOGA_AI_* below) and does not affect the install flow.
#
# Color modes (PHONEINFOGA_COLOR):
#   auto    detect terminal capability (default)
#   rainbow truecolor rainbow gradient banner + cycling log accents
#   neon    256-color neon palette
#   mono    no color
#   off     alias for mono
#

set -euo pipefail

REPO="sundowndev/phoneinfoga"
VERSION="${PHONEINFOGA_VERSION:-latest}"
COLOR_MODE="${PHONEINFOGA_COLOR:-auto}"
NO_BANNER="${PHONEINFOGA_NO_BANNER:-0}"
TMPDIR_INSTALL=""
SPINNER_PID=""

# AI assistant state (see the "AI assistant" section near the end of this
# file). Declared here so `set -u` doesn't choke on first reference.
AI_HOST=""
AI_MODEL=""
AI_TIMEOUT=""
AI_JSON_TOOL=""
AI_JSON_OUTPUT=0
IN_AI_SUBCOMMAND=0
AI_GUI_TMPFILE=""
AI_GUI_HTML_FILE=""
AI_GUI_SERVER_FILE=""
AI_SCRIPT_PATH=""
AI_RESULT_ANSWER=""
AI_RESULT_CLAIMS="[]"
AI_RESULT_VERIFICATION=""
AI_RESULT_FINAL=""
AI_RESULT_HAD_FAILURE=0
AI_RESULT_SKIPPED_VERIFY=0

cleanup() {
  [ -n "${SPINNER_PID}" ] && kill "${SPINNER_PID}" 2>/dev/null || true
  [ -n "${TMPDIR_INSTALL}" ] && rm -rf "${TMPDIR_INSTALL}"
  [ -n "${AI_GUI_TMPFILE}" ] && rm -f "${AI_GUI_TMPFILE}"
  [ -n "${AI_GUI_HTML_FILE}" ] && rm -f "${AI_GUI_HTML_FILE}"
  [ -n "${AI_GUI_SERVER_FILE}" ] && rm -f "${AI_GUI_SERVER_FILE}"
  # restore cursor in case a spinner left it hidden -- stderr, so it never
  # contaminates stdout when it's captured (e.g. `ai ... --json`)
  printf '\033[?25h' >&2 2>/dev/null || true
}
trap cleanup EXIT

# ---------------------------------------------------------------------------
# Color engine
# ---------------------------------------------------------------------------

detect_color_support() {
  # Honour explicit off-switches and NO_COLOR (https://no-color.org/).
  if [ -n "${NO_COLOR:-}" ]; then echo "mono"; return; fi
  case "${COLOR_MODE}" in
    rainbow|neon|mono|off) echo "${COLOR_MODE/off/mono}"; return ;;
  esac
  # auto:
  if [ ! -t 1 ]; then echo "mono"; return; fi
  case "${COLORTERM:-}" in
    truecolor|24bit) echo "rainbow"; return ;;
  esac
  if command -v tput >/dev/null 2>&1; then
    local colors
    colors="$(tput colors 2>/dev/null || echo 0)"
    if [ "${colors:-0}" -ge 256 ]; then echo "neon"; return; fi
    if [ "${colors:-0}" -ge 8 ];   then echo "neon"; return; fi
  fi
  echo "mono"
}

ACTIVE_COLOR="$(detect_color_support)"

# Truecolor escape: rgb foreground.
rgb() { printf '\033[38;2;%d;%d;%dm' "$1" "$2" "$3"; }
# 256-color escape: indexed foreground.
fg256() { printf '\033[38;5;%dm' "$1"; }

c_reset='\033[0m'
c_dim='\033[2m'

# Cycling palettes ------------------------------------------------------------
# RAINBOW_PAL: truecolor hex tuples for smooth gradients.
# NEON_PAL:    256-color indices that pop on dark + light terminals.
RAINBOW_PAL=(
  '255 0 102'   '255 87  34'  '255 193 7'   '139 195 74'
  '0   200 150' '0   188 212' '63  81  181' '156 39  176'
)
NEON_PAL=(198 208 220 154 49 45 33 99 201)

palette_size() {
  case "${ACTIVE_COLOR}" in
    rainbow) echo "${#RAINBOW_PAL[@]}" ;;
    neon)    echo "${#NEON_PAL[@]}" ;;
    *)       echo 1 ;;
  esac
}

# palette_color N -> outputs the ANSI sequence for slot N of the active palette
palette_color() {
  local idx="$1"
  case "${ACTIVE_COLOR}" in
    rainbow)
      local n="${#RAINBOW_PAL[@]}"
      idx=$(( idx % n ))
      # shellcheck disable=SC2206
      local rgb_arr=( ${RAINBOW_PAL[$idx]} )
      rgb "${rgb_arr[0]}" "${rgb_arr[1]}" "${rgb_arr[2]}"
      ;;
    neon)
      local n="${#NEON_PAL[@]}"
      idx=$(( idx % n ))
      fg256 "${NEON_PAL[$idx]}"
      ;;
    *) : ;;  # mono: emit nothing
  esac
}

# colorize_text TEXT [OFFSET] -- paints each char with the next palette slot.
colorize_text() {
  local text="$1" offset="${2:-0}" out="" i ch n
  if [ "${ACTIVE_COLOR}" = "mono" ]; then
    printf '%s' "$text"
    return
  fi
  n="$(palette_size)"
  for (( i=0; i<${#text}; i++ )); do
    ch="${text:i:1}"
    if [ "$ch" = " " ]; then
      out+="$ch"
      continue
    fi
    out+="$(palette_color $(( (i + offset) % n )))${ch}"
  done
  printf '%b%b' "$out" "$c_reset"
}

# ---------------------------------------------------------------------------
# Banner
# ---------------------------------------------------------------------------

print_banner() {
  [ "${NO_BANNER}" = "1" ] && return
  [ ! -t 1 ] && return
  local lines=(
'  ____  _                      ___        __                  '
' |  _ \| |__   ___  _ __   ___|_ _|_ __  / _| ___   __ _  __ _'
' | |_) | `_ \ / _ \| `_ \ / _ \| || `_ \| |_ / _ \ / _` |/ _` |'
' |  __/| | | | (_) | | | |  __/| || | | |  _| (_) | (_| | (_| |'
' |_|   |_| |_|\___/|_| |_|\___|___|_| |_|_|  \___/ \__, |\__,_|'
'                                                   |___/       '
  )
  local i
  for i in "${!lines[@]}"; do
    colorize_text "${lines[$i]}" "$(( i * 2 ))"
    printf '\n'
  done
  local tag="  advanced installer · color: ${ACTIVE_COLOR} · target: ${REPO}"
  if [ "${ACTIVE_COLOR}" = "mono" ]; then
    printf '%s\n\n' "${tag}"
  else
    printf '%b%s%b\n\n' "${c_dim}" "${tag}" "${c_reset}"
  fi
}

# ---------------------------------------------------------------------------
# Logging — each call advances a global color cursor for a cycling effect.
# ---------------------------------------------------------------------------

LOG_TICK=0

render_tag() {
  # render_tag SYMBOL --> echoes the bracketed tag in the current cycle color
  local sym="$1" col
  if [ "${ACTIVE_COLOR}" = "mono" ]; then
    printf '[%s]' "$sym"
    return
  fi
  col="$(palette_color "${LOG_TICK}")"
  printf '%b[%s]%b' "${col}" "${sym}" "${c_reset}"
  LOG_TICK=$(( LOG_TICK + 1 ))
}

log()  { printf '%b %s\n' "$(render_tag '*')" "$*"; }
ok()   { printf '%b %s\n' "$(render_tag '+')" "$*"; }
warn() { printf '%b %s\n' "$(render_tag '!')" "$*" >&2; }
die() {
  if [ "${ACTIVE_COLOR}" = "mono" ]; then
    printf '[x] %s\n' "$*" >&2
  else
    printf '\033[1;91m[x]\033[0m %s\n' "$*" >&2
  fi
  ai_try_autodiagnose "$*"
  exit 1
}

# ---------------------------------------------------------------------------
# Spinner — cycles through palette while a background task runs.
# ---------------------------------------------------------------------------

spinner_start() {
  [ ! -t 1 ] && return
  [ "${ACTIVE_COLOR}" = "mono" ] && return
  local msg="$1"
  printf '\033[?25l'  # hide cursor
  (
    local frames=( '⠋' '⠙' '⠹' '⠸' '⠼' '⠴' '⠦' '⠧' '⠇' '⠏' )
    local i=0 n
    n="$(palette_size)"
    while :; do
      local f="${frames[$(( i % ${#frames[@]} ))]}"
      local col
      col="$(palette_color $(( i % n )))"
      printf '\r%b%s%b %s' "${col}" "${f}" "${c_reset}" "${msg}"
      i=$(( i + 1 ))
      sleep 0.08
    done
  ) &
  SPINNER_PID=$!
  disown "${SPINNER_PID}" 2>/dev/null || true
}

spinner_stop() {
  [ -z "${SPINNER_PID}" ] && return
  kill "${SPINNER_PID}" 2>/dev/null || true
  wait "${SPINNER_PID}" 2>/dev/null || true
  SPINNER_PID=""
  # clear the spinner line, restore cursor
  printf '\r\033[2K\033[?25h'
}

# Run a command silently with the spinner; on failure replay its output.
with_spinner() {
  local msg="$1"; shift
  local logfile
  logfile="$(mktemp)"
  spinner_start "${msg}"
  if "$@" >"${logfile}" 2>&1; then
    spinner_stop
    rm -f "${logfile}"
    ok "${msg}"
    return 0
  else
    local rc=$?
    spinner_stop
    warn "${msg} — failed"
    cat "${logfile}" >&2
    rm -f "${logfile}"
    return "${rc}"
  fi
}

# ---------------------------------------------------------------------------
# Detection + asset selection
# ---------------------------------------------------------------------------

require() {
  command -v "$1" >/dev/null 2>&1 || die "missing required command: $1"
}

detect_os() {
  if [ -n "${PREFIX:-}" ] && [ -d "${PREFIX}" ] && command -v termux-info >/dev/null 2>&1; then
    echo "termux"
    return
  fi
  case "$(uname -s)" in
    Linux)  echo "linux"  ;;
    Darwin) echo "darwin" ;;
    *)      die "unsupported OS: $(uname -s)" ;;
  esac
}

detect_arch() {
  case "$(uname -m)" in
    x86_64|amd64)      echo "x86_64" ;;
    aarch64|arm64)     echo "arm64"  ;;
    armv7l|armv7|armv6l) echo "armv6" ;;
    i386|i686)         echo "i386"   ;;
    *) die "unsupported architecture: $(uname -m)" ;;
  esac
}

choose_install_dir() {
  if [ -n "${PHONEINFOGA_PREFIX:-}" ]; then
    echo "${PHONEINFOGA_PREFIX}/bin"
  elif [ "$1" = "termux" ] && [ -n "${PREFIX:-}" ]; then
    echo "${PREFIX}/bin"
  elif [ -w /usr/local/bin ]; then
    echo "/usr/local/bin"
  else
    echo "${HOME}/.local/bin"
  fi
}

fetch_release_json() {
  local url
  if [ "${VERSION}" = "latest" ]; then
    url="https://api.github.com/repos/${REPO}/releases/latest"
  else
    url="https://api.github.com/repos/${REPO}/releases/tags/${VERSION}"
  fi
  curl -fsSL \
    -H "Accept: application/vnd.github+json" \
    ${GITHUB_TOKEN:+-H "Authorization: Bearer ${GITHUB_TOKEN}"} \
    "${url}"
}

pick_asset_url() {
  local os="$1" arch="$2" json="$3"
  printf '%s' "$json" | python3 -c '
import json, sys
os_name, arch = sys.argv[1], sys.argv[2].lower()
data = json.load(sys.stdin)
matches = []
for asset in data.get("assets", []):
    name = asset["name"].lower()
    if not (name.endswith(".tar.gz") or name.endswith(".tgz")):
        continue
    if os_name not in name or arch not in name:
        continue
    matches.append((asset["name"], asset["browser_download_url"]))
matches.sort(key=lambda c: len(c[0]))
if matches:
    print(matches[0][1])
' "$os" "$arch"
}

pick_asset_url_jq() {
  local os="$1" arch="$2" json="$3"
  printf '%s' "$json" | jq -r --arg os "$os" --arg arch "$arch" '
    .assets
    | map(select(.name | ascii_downcase | test("\\.(tar\\.gz|tgz)$")))
    | map(select(.name | ascii_downcase | contains($os)))
    | map(select(.name | ascii_downcase | contains($arch | ascii_downcase)))
    | sort_by(.name | length)
    | .[0].browser_download_url // empty
  '
}

# ---------------------------------------------------------------------------
# Main flow
# ---------------------------------------------------------------------------

main() {
  print_banner

  require curl
  require tar
  require uname

  local os arch install_dir tmp json url archive
  os="$(detect_os)"
  arch="$(detect_arch)"
  install_dir="$(choose_install_dir "$os")"

  local asset_os="$os"
  [ "$asset_os" = "termux" ] && asset_os="linux"

  log "OS: $(colorize_text "$os" 1)  arch: $(colorize_text "$arch" 3)"
  log "install dir: $install_dir"
  log "version: ${VERSION}"

  log "fetching release metadata..."
  json="$(fetch_release_json)" || die "could not reach GitHub API"

  if command -v jq >/dev/null 2>&1; then
    url="$(pick_asset_url_jq "$asset_os" "$arch" "$json")"
  elif command -v python3 >/dev/null 2>&1; then
    url="$(pick_asset_url "$asset_os" "$arch" "$json")"
  else
    die "need either 'jq' or 'python3' to parse the release manifest"
  fi
  [ -n "$url" ] || die "no release asset matches ${asset_os}/${arch}"

  log "asset: $(basename "$url")"
  TMPDIR_INSTALL="$(mktemp -d)"
  tmp="${TMPDIR_INSTALL}"
  archive="${tmp}/phoneinfoga.tar.gz"

  with_spinner "downloading release" curl -fsSL -o "$archive" "$url"
  with_spinner "extracting archive"  tar -xzf "$archive" -C "$tmp"

  local bin="${tmp}/phoneinfoga"
  [ -f "$bin" ] || bin="$(find "$tmp" -maxdepth 3 -type f -name phoneinfoga | head -n1)"
  [ -n "$bin" ] && [ -f "$bin" ] || die "phoneinfoga binary not found in archive"

  mkdir -p "$install_dir"
  install -m 0755 "$bin" "${install_dir}/phoneinfoga"

  ok "installed: ${install_dir}/phoneinfoga"
  case ":${PATH}:" in
    *":${install_dir}:"*) ;;
    *) warn "${install_dir} is not in \$PATH — add it to your shell rc to use 'phoneinfoga' directly" ;;
  esac

  if command -v phoneinfoga >/dev/null 2>&1; then
    phoneinfoga version || true
  else
    "${install_dir}/phoneinfoga" version || true
  fi
}

# ---------------------------------------------------------------------------
# AI assistant (RAG + chain-of-verification), subcommand: `ai`
#
# Talks to a local Ollama server. Never executes a command the model
# suggests -- claim verification is a fixed predicate matcher over known
# patterns (tool availability, file/dir existence, writability, $PATH
# membership) only.
# ---------------------------------------------------------------------------

ai_json_tool() {
  if [ -z "${AI_JSON_TOOL}" ]; then
    if command -v jq >/dev/null 2>&1; then
      AI_JSON_TOOL="jq"
    elif command -v python3 >/dev/null 2>&1; then
      AI_JSON_TOOL="python3"
    else
      die "need either 'jq' or 'python3' for the ai assistant"
    fi
  fi
  printf '%s' "${AI_JSON_TOOL}"
}

# ai_extract_field JSON FIELD -- top-level string field, fail-soft (always exit 0).
ai_extract_field() {
  local json="$1" field="$2" tool
  tool="$(ai_json_tool)"
  if [ "$tool" = "jq" ]; then
    printf '%s' "$json" | jq -r --arg f "$field" '.[$f]? // empty' 2>/dev/null || true
  else
    printf '%s' "$json" | python3 -c '
import json, sys
field = sys.argv[1]
try:
    data = json.load(sys.stdin)
except Exception:
    sys.exit(0)
val = data.get(field) if isinstance(data, dict) else None
if val:
    print(val)
' "$field" 2>/dev/null || true
  fi
}

# ai_extract_array_field JSON FIELD -- re-serialized JSON array, fail-soft (defaults to "[]").
ai_extract_array_field() {
  local json="$1" field="$2" tool
  tool="$(ai_json_tool)"
  if [ "$tool" = "jq" ]; then
    printf '%s' "$json" | jq -c --arg f "$field" '.[$f]? // []' 2>/dev/null || echo "[]"
  else
    printf '%s' "$json" | python3 -c '
import json, sys
field = sys.argv[1]
try:
    data = json.load(sys.stdin)
except Exception:
    print("[]")
    sys.exit(0)
val = data.get(field) if isinstance(data, dict) else None
print(json.dumps(val if isinstance(val, list) else []))
' "$field" 2>/dev/null || echo "[]"
  fi
}

ai_extract_model_names() {
  local json="$1" tool
  tool="$(ai_json_tool)"
  if [ "$tool" = "jq" ]; then
    printf '%s' "$json" | jq -r '.models[]?.name? // empty' 2>/dev/null || true
  else
    printf '%s' "$json" | python3 -c '
import json, sys
try:
    data = json.load(sys.stdin)
except Exception:
    sys.exit(0)
for m in data.get("models", []) or []:
    name = m.get("name")
    if name:
        print(name)
' 2>/dev/null || true
  fi
}

ai_extract_message_content() {
  local json="$1" tool
  tool="$(ai_json_tool)"
  if [ "$tool" = "jq" ]; then
    printf '%s' "$json" | jq -r '.message.content? // empty' 2>/dev/null || true
  else
    printf '%s' "$json" | python3 -c '
import json, sys
try:
    data = json.load(sys.stdin)
except Exception:
    sys.exit(0)
content = (data.get("message") or {}).get("content")
if content:
    print(content)
' 2>/dev/null || true
  fi
}

# ai_chat_payload MODEL SYSTEM_PROMPT USER_PROMPT WANT_JSON -- builds an
# Ollama /api/chat request body. Values are always passed as jq --arg /
# python3 argv, never string-concatenated into JSON.
ai_chat_payload() {
  local model="$1" system="$2" user="$3" want_json="$4" tool
  tool="$(ai_json_tool)"
  if [ "$tool" = "jq" ]; then
    if [ "$want_json" = "1" ]; then
      jq -n --arg model "$model" --arg sys "$system" --arg usr "$user" \
        '{model: $model, stream: false, format: "json", messages: [{role: "system", content: $sys}, {role: "user", content: $usr}]}'
    else
      jq -n --arg model "$model" --arg sys "$system" --arg usr "$user" \
        '{model: $model, stream: false, messages: [{role: "system", content: $sys}, {role: "user", content: $usr}]}'
    fi
  else
    python3 -c '
import json, sys
model, system, user, want_json = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4]
payload = {
    "model": model,
    "stream": False,
    "messages": [
        {"role": "system", "content": system},
        {"role": "user", "content": user},
    ],
}
if want_json == "1":
    payload["format"] = "json"
print(json.dumps(payload))
' "$model" "$system" "$user" "$want_json"
  fi
}

ai_call_ollama() {
  local payload="$1" response err
  response="$(curl -fsS --max-time "${AI_TIMEOUT}" \
    -H 'Content-Type: application/json' \
    -d "${payload}" \
    "${AI_HOST}/api/chat" 2>/dev/null)" || die "Ollama request failed — is 'ollama serve' still running?"

  err="$(ai_extract_field "${response}" "error")"
  [ -n "${err}" ] && die "Ollama error: ${err}"

  ai_extract_message_content "${response}"
}

ai_check_prereqs() {
  local tags_json have_ollama=0
  command -v ollama >/dev/null 2>&1 && have_ollama=1

  tags_json="$(curl -fsS --max-time 5 "${AI_HOST}/api/tags" 2>/dev/null)" || tags_json=""
  if [ -z "${tags_json}" ]; then
    if [ "${have_ollama}" -eq 0 ] && [ "${AI_HOST}" = "http://localhost:11434" ]; then
      die "Ollama is not installed. Install it from https://ollama.com, then run: ollama pull ${AI_MODEL}"
    else
      die "Could not reach Ollama at ${AI_HOST}. Start it with 'ollama serve' or check PHONEINFOGA_AI_HOST."
    fi
  fi

  local base_model names m have_model=0
  base_model="${AI_MODEL%%:*}"
  names="$(ai_extract_model_names "${tags_json}")"
  while IFS= read -r m; do
    [ -z "$m" ] && continue
    [ "${m%%:*}" = "${base_model}" ] && have_model=1 && break
  done <<< "${names}"

  if [ "${have_model}" -eq 0 ]; then
    die "Model '${AI_MODEL}' is not available on ${AI_HOST}. Pull it first: ollama pull ${AI_MODEL}"
  fi
}

# ---- dynamic RAG-style context retrieval -----------------------------------

ai_strip_heading_marks() {
  local h="$1"
  while [ "${h#\#}" != "$h" ]; do
    h="${h#\#}"
  done
  h="${h# }"
  printf '%s' "$h"
}

ai_embedded_usage() {
  cat <<'EOF'
# Usage

  bash phoneinfoga.sh                # install latest
  PHONEINFOGA_VERSION=v2.11.0 bash phoneinfoga.sh   # pin a version
  PHONEINFOGA_PREFIX=$HOME/.local bash phoneinfoga.sh
  bash phoneinfoga.sh ai "question"  # ask the local AI assistant
  bash phoneinfoga.sh ai gui         # open the AI assistant web GUI

# Options

  PHONEINFOGA_VERSION      Pin a specific release tag. Default: latest.
  PHONEINFOGA_PREFIX       Install under <prefix>/bin instead of the default.
  PHONEINFOGA_COLOR        auto (default), rainbow, neon, mono/off.
  PHONEINFOGA_NO_BANNER    Set to 1 to skip the ASCII banner.
  NO_COLOR                 Standard opt-out - disables all color output.
  GITHUB_TOKEN             Optional, used to avoid rate-limiting on the GitHub API.
  PHONEINFOGA_AI_HOST      Ollama server URL. Default: http://localhost:11434.
  PHONEINFOGA_AI_MODEL     Ollama model to use. Default: hermes3.
  PHONEINFOGA_AI_AUTODIAG  Set to 0 to disable automatic failure diagnosis.

# Requirements

  curl, tar, and either jq or python3. The ai subcommand additionally needs
  a local Ollama server; the gui mode additionally needs python3.
EOF
}

ai_load_corpus() {
  local candidates=("./README.md") script_dir
  if [ -n "${BASH_SOURCE[0]:-}" ] && [ -f "${BASH_SOURCE[0]}" ]; then
    script_dir="$(cd "$(dirname -- "${BASH_SOURCE[0]}")" 2>/dev/null && pwd -P)" || script_dir=""
    [ -n "$script_dir" ] && candidates+=("${script_dir}/README.md")
  fi

  local f
  for f in "${candidates[@]}"; do
    if [ -f "$f" ] && [ -r "$f" ]; then
      cat "$f"
      return
    fi
  done

  ai_embedded_usage
}

# ai_retrieve_context QUESTION -- keyword-scores README/doc sections against
# the question and returns the top-scoring snippets (real retrieval, not a
# static dump); falls back to Usage/Options if nothing scores.
ai_retrieve_context() {
  local question="$1" corpus
  corpus="$(ai_load_corpus)"

  local headers=() bodies=() cur_header="Intro" cur_body="" line
  while IFS= read -r line || [ -n "$line" ]; do
    case "$line" in
      '#'*)
        headers+=("$cur_header")
        bodies+=("$cur_body")
        cur_header="$(ai_strip_heading_marks "$line")"
        cur_body=""
        ;;
      *)
        cur_body="${cur_body}${line}
"
        ;;
    esac
  done <<< "$corpus"
  headers+=("$cur_header")
  bodies+=("$cur_body")

  local stopwords=" the a an is are do does how why what when where can i to of for in on with my your me and or it this that "
  local cleaned tokens=() keep=() tok
  cleaned="$(printf '%s' "$question" | tr '[:upper:]' '[:lower:]' | tr -c 'a-z0-9' ' ')"
  read -ra tokens <<< "$cleaned"
  for tok in "${tokens[@]}"; do
    [ "${#tok}" -lt 3 ] && continue
    case "$stopwords" in *" ${tok} "*) continue ;; esac
    keep+=("$tok")
  done

  local n idx score header_lc body_lc scored=""
  n="${#headers[@]}"
  for (( idx=0; idx<n; idx++ )); do
    score=0
    header_lc="$(printf '%s' "${headers[$idx]}" | tr '[:upper:]' '[:lower:]')"
    body_lc="$(printf '%s' "${bodies[$idx]}" | tr '[:upper:]' '[:lower:]')"
    for tok in "${keep[@]}"; do
      case "$header_lc" in *"$tok"*) score=$((score + 2)) ;; esac
      case "$body_lc" in *"$tok"*) score=$((score + 1)) ;; esac
    done
    scored="${scored}${score}"$'\t'"${idx}"$'\n'
  done

  local top selected=() sel_score sel_idx total_score=0
  top="$(printf '%s' "$scored" | sort -t "$(printf '\t')" -k1,1nr | head -n 3)"
  while IFS=$'\t' read -r sel_score sel_idx; do
    [ -z "$sel_idx" ] && continue
    selected+=("$sel_idx")
    total_score=$((total_score + sel_score))
  done <<< "$top"

  if [ "$total_score" -eq 0 ]; then
    selected=()
    for (( idx=0; idx<n; idx++ )); do
      header_lc="$(printf '%s' "${headers[$idx]}" | tr '[:upper:]' '[:lower:]')"
      case "$header_lc" in *usage*|*option*) selected+=("$idx") ;; esac
    done
    if [ "${#selected[@]}" -eq 0 ]; then
      for (( idx=0; idx<n && idx<2; idx++ )); do
        selected+=("$idx")
      done
    fi
  fi

  local out="" snippet total_len=0 max_total=2000 max_snip=400
  for sel_idx in "${selected[@]}"; do
    snippet="${headers[$sel_idx]}: ${bodies[$sel_idx]}"
    snippet="${snippet:0:max_snip}"
    if [ $(( total_len + ${#snippet} )) -gt "$max_total" ]; then
      break
    fi
    out="${out}${snippet}"$'\n'
    total_len=$(( total_len + ${#snippet} ))
  done

  printf '%s' "$out"
}

ai_context_gather() {
  local question="$1" os arch install_dir
  os="$(detect_os 2>/dev/null)" || os="unknown"
  arch="$(detect_arch 2>/dev/null)" || arch="unknown"
  install_dir="$(choose_install_dir "$os" 2>/dev/null)" || install_dir="unknown"

  local t tools_status=""
  for t in jq python3 curl tar ollama; do
    if command -v "$t" >/dev/null 2>&1; then
      tools_status="${tools_status}${t}: available"$'\n'
    else
      tools_status="${tools_status}${t}: missing"$'\n'
    fi
  done

  local writable="no"
  if [ -d "$install_dir" ] && [ -w "$install_dir" ]; then
    writable="yes"
  elif [ ! -d "$install_dir" ] && [ -w "$(dirname -- "$install_dir")" ]; then
    writable="yes (parent directory is writable)"
  fi

  local retrieved
  retrieved="$(ai_retrieve_context "$question")"

  printf 'System facts:\n- OS: %s\n- Arch: %s\n- Install dir would be: %s (writable: %s)\n- Tools:\n%s\nRelevant documentation:\n%s\n' \
    "$os" "$arch" "$install_dir" "$writable" "$tools_status" "$retrieved"
}

# ---- chain-of-verification --------------------------------------------------

# ai_verify_claim CLAIM_TEXT -- fixed predicate matcher only. Never executes
# anything the model proposes; only recognizes a small set of known patterns.
ai_verify_claim() {
  local claim="$1" claim_lc path tool cand
  claim_lc="$(printf '%s' "$claim" | tr '[:upper:]' '[:lower:]')"
  path="$(printf '%s' "$claim" | grep -oE '(/[^ ,;]+)+' | head -n1)"

  case "$claim_lc" in
    *available*|*installed*)
      tool=""
      for cand in jq python3 curl tar ollama git bash; do
        case "$claim_lc" in *"$cand"*) tool="$cand"; break ;; esac
      done
      if [ -n "$tool" ]; then
        if command -v "$tool" >/dev/null 2>&1; then
          printf 'PASS\t%s' "$claim"
        else
          printf 'FAIL\t%s (not found on PATH)' "$claim"
        fi
      else
        printf 'SKIP\t%s (not locally checkable)' "$claim"
      fi
      ;;
    *writable*)
      if [ -n "$path" ] && [ -w "$path" ]; then
        printf 'PASS\t%s' "$claim"
      elif [ -n "$path" ]; then
        printf 'FAIL\t%s (not writable)' "$claim"
      else
        printf 'SKIP\t%s (not locally checkable)' "$claim"
      fi
      ;;
    *exist*)
      if [ -n "$path" ] && [ -e "$path" ]; then
        printf 'PASS\t%s' "$claim"
      elif [ -n "$path" ]; then
        printf 'FAIL\t%s (not found)' "$claim"
      else
        printf 'SKIP\t%s (not locally checkable)' "$claim"
      fi
      ;;
    *"on path"*|*'in $path'*)
      if [ -n "$path" ]; then
        case ":${PATH}:" in
          *":${path}:"*) printf 'PASS\t%s' "$claim" ;;
          *) printf 'FAIL\t%s (not on PATH)' "$claim" ;;
        esac
      else
        printf 'SKIP\t%s (not locally checkable)' "$claim"
      fi
      ;;
    *)
      printf 'SKIP\t%s (not locally checkable)' "$claim"
      ;;
  esac
}

ai_verify_claims() {
  local claims_json="$1" tool raw line
  tool="$(ai_json_tool)"
  if [ "$tool" = "jq" ]; then
    raw="$(printf '%s' "$claims_json" | jq -r '.[]? // empty' 2>/dev/null)" || raw=""
  else
    raw="$(printf '%s' "$claims_json" | python3 -c '
import json, sys
try:
    data = json.load(sys.stdin)
except Exception:
    sys.exit(0)
for c in (data or []):
    if c:
        print(c)
' 2>/dev/null)" || raw=""
  fi

  while IFS= read -r line; do
    [ -z "$line" ] && continue
    ai_verify_claim "$line"
    printf '\n'
  done <<< "$raw"
}

# ---- two-call chain-of-verification flow -----------------------------------

ai_ask_initial() {
  local question="$1" context="$2" system user payload response answer
  system="You are the PhoneInfoga installer local help assistant. Use the provided context about this machine and the installer docs to answer the user question about installing or using phoneinfoga.sh. Respond with ONLY a JSON object of the form {\"answer\": \"...\", \"claims\": [\"...\"]} where claims is a list of up to 5 short, concrete, locally-checkable factual claims your answer relies on (for example: jq is available, /usr/local/bin is writable). Do not include anything outside the JSON object."
  user="$(printf 'Context:\n%s\n\nQuestion: %s' "$context" "$question")"

  payload="$(ai_chat_payload "${AI_MODEL}" "$system" "$user" "1")"
  response="$(ai_call_ollama "$payload")"

  answer="$(ai_extract_field "$response" "answer")"
  if [ -z "$answer" ]; then
    AI_RESULT_ANSWER="$response"
    AI_RESULT_CLAIMS="[]"
    AI_RESULT_SKIPPED_VERIFY=1
  else
    AI_RESULT_ANSWER="$answer"
    AI_RESULT_CLAIMS="$(ai_extract_array_field "$response" "claims")"
    AI_RESULT_SKIPPED_VERIFY=0
  fi
}

ai_ask_final() {
  local question="$1" context="$2" draft="$3" verify_table="$4" system user payload
  system="You previously drafted an answer to a PhoneInfoga installer question, along with some claims. This machine has now checked those claims. Given the verification results, produce a corrected, confirmed, concise final answer. Respond with plain text only, no JSON."
  user="$(printf 'Context:\n%s\n\nQuestion: %s\n\nDraft answer: %s\n\nVerification results (PASS means confirmed on this machine, FAIL means contradicted, SKIP means not checkable):\n%s\n\nWrite the final answer.' \
    "$context" "$question" "$draft" "$verify_table")"
  payload="$(ai_chat_payload "${AI_MODEL}" "$system" "$user" "0")"
  ai_call_ollama "$payload"
}

# ai_answer_question QUESTION -- orchestrates context -> initial call ->
# verify -> final call, filling the AI_RESULT_* globals. Progress is logged
# to stderr only; nothing is written to stdout, so callers that need clean
# stdout (ai_render_json, the gui subprocess bridge) are never contaminated.
# Call ai_render_text or ai_render_json afterward to print the result.
ai_answer_question() {
  local question="$1" context verify_table final

  log "gathering context..." >&2
  context="$(ai_context_gather "$question")"

  log "thinking (first run can be slow while the model loads)..." >&2
  ai_ask_initial "$question" "$context"

  AI_RESULT_HAD_FAILURE=0
  if [ "${AI_RESULT_SKIPPED_VERIFY}" -eq 1 ]; then
    warn "model did not return structured claims — skipping verification"
    AI_RESULT_FINAL="${AI_RESULT_ANSWER}"
    AI_RESULT_VERIFICATION=""
  else
    log "verifying claims against this machine..." >&2
    verify_table="$(ai_verify_claims "${AI_RESULT_CLAIMS}")"
    case "$verify_table" in *FAIL*) AI_RESULT_HAD_FAILURE=1 ;; esac
    AI_RESULT_VERIFICATION="$verify_table"

    log "confirming final answer..." >&2
    final="$(ai_ask_final "$question" "$context" "${AI_RESULT_ANSWER}" "$verify_table")"
    AI_RESULT_FINAL="${final:-${AI_RESULT_ANSWER}}"
  fi
}

ai_render_text() {
  printf '\n%s\n\n' "${AI_RESULT_FINAL}"
  if [ -n "${AI_RESULT_VERIFICATION}" ]; then
    printf 'Verification:\n%s\n' "${AI_RESULT_VERIFICATION}"
  fi
  if [ "${AI_RESULT_HAD_FAILURE}" -eq 1 ]; then
    warn "one or more claims failed verification — the answer above was corrected accordingly"
  fi
}

ai_render_json() {
  local tool
  tool="$(ai_json_tool)"
  if [ "$tool" = "jq" ]; then
    printf '%s' "${AI_RESULT_VERIFICATION}" | jq -R -s \
      --arg answer "${AI_RESULT_FINAL}" \
      --argjson had_failure "${AI_RESULT_HAD_FAILURE}" \
      '(split("\n") | map(select(length > 0) | split("\t") | {status: .[0], claim: (.[1:] | join("\t"))})) as $verification
       | {answer: $answer, verification: $verification, had_failure: ($had_failure == 1)}'
  else
    python3 -c '
import json, sys
answer = sys.argv[1]
had_failure = sys.argv[2] == "1"
verification_raw = sys.stdin.read()
verification = []
for line in verification_raw.splitlines():
    if not line:
        continue
    parts = line.split("\t", 1)
    verification.append({"status": parts[0], "claim": parts[1] if len(parts) > 1 else ""})
print(json.dumps({"answer": answer, "verification": verification, "had_failure": had_failure}))
' "${AI_RESULT_FINAL}" "${AI_RESULT_HAD_FAILURE}" <<< "${AI_RESULT_VERIFICATION}"
  fi
}

ai_repl() {
  if [ ! -t 0 ]; then
    warn "REPL needs an interactive terminal; pass your question as an argument instead:"
    warn "  phoneinfoga.sh ai \"how do I fix permission denied\""
    return 1
  fi
  log "AI assistant ready (model: ${AI_MODEL}). Type 'exit' or 'quit' to leave."
  local line
  while IFS= read -r -p '> ' line; do
    case "$line" in
      exit|quit|'') break ;;
    esac
    ai_answer_question "$line"
    ai_render_text
  done
}

# ---- web GUI ----------------------------------------------------------------

# ai_resolve_script_path -- sets AI_SCRIPT_PATH to a persistent, re-invocable
# copy of this script. When run via `bash <(curl ...)`, BASH_SOURCE[0] is an
# unseekable fd, not a real file, so we snapshot it up front while it's still
# readable.
ai_resolve_script_path() {
  local src="${BASH_SOURCE[0]:-}"
  if [ -n "$src" ] && [ -f "$src" ]; then
    local dir
    dir="$(cd "$(dirname -- "$src")" 2>/dev/null && pwd -P)" || dir=""
    if [ -n "$dir" ] && [ -f "${dir}/$(basename -- "$src")" ]; then
      AI_SCRIPT_PATH="${dir}/$(basename -- "$src")"
      return
    fi
  fi

  AI_GUI_TMPFILE="$(mktemp)"
  if [ -n "$src" ]; then
    cat "$src" > "${AI_GUI_TMPFILE}" 2>/dev/null || true
  fi
  # A `bash <(curl ...)` process substitution is a one-shot, unseekable pipe:
  # by the time execution reaches this final dispatch code, bash's own
  # parser has already consumed every byte, so re-reading it here yields
  # nothing. Detect that (empty snapshot) and fail honestly instead of
  # handing the GUI server a broken, empty copy of the script.
  if [ -s "${AI_GUI_TMPFILE}" ]; then
    chmod +x "${AI_GUI_TMPFILE}"
    AI_SCRIPT_PATH="${AI_GUI_TMPFILE}"
  else
    die "gui mode needs to re-invoke this script from a persistent file, but it was started via a one-shot pipe or process substitution whose source can no longer be read. Save it to a file first (e.g. clone this repo, or redirect the curl output to phoneinfoga.sh) and run 'bash phoneinfoga.sh ai gui' from that file instead."
  fi
}

ai_gui_html() {
  cat <<'HTMLEOF'
<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>PhoneInfoga AI Assistant</title>
<style>
  :root { color-scheme: dark; --bg:#0f1115; --panel:#161a21; --bubble-user:#2b5cff; --text:#e7e9ee; --muted:#8a93a3; --accent:#4fd1c5; --pass:#34d399; --fail:#f87171; --skip:#9ca3af; }
  * { box-sizing: border-box; }
  body { margin:0; font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif; background:radial-gradient(1200px 600px at 20% -10%, #1a2333 0%, var(--bg) 60%); color:var(--text); height:100vh; display:flex; flex-direction:column; }
  header { padding:18px 24px; display:flex; align-items:center; gap:10px; border-bottom:1px solid #232833; }
  header .dot { width:10px; height:10px; border-radius:50%; background:var(--accent); box-shadow:0 0 10px var(--accent); }
  header h1 { font-size:16px; margin:0; font-weight:600; }
  header .model { margin-left:auto; font-size:12px; color:var(--muted); }
  #log { flex:1; overflow-y:auto; padding:24px; display:flex; flex-direction:column; gap:14px; }
  .msg { max-width:70%; padding:12px 16px; border-radius:14px; line-height:1.45; white-space:pre-wrap; }
  .msg.user { align-self:flex-end; background:var(--bubble-user); color:#fff; border-bottom-right-radius:4px; }
  .msg.ai { align-self:flex-start; background:var(--panel); border:1px solid #232833; border-bottom-left-radius:4px; }
  .msg.error { align-self:flex-start; background:#3b1f22; border:1px solid #5c2b2f; color:#ffb4b4; }
  .verify { margin-top:10px; font-size:12px; }
  .verify div { display:flex; gap:6px; align-items:baseline; margin-top:4px; color:var(--muted); }
  .verify .status { font-weight:700; }
  .verify .PASS { color:var(--pass); }
  .verify .FAIL { color:var(--fail); }
  .verify .SKIP { color:var(--skip); }
  .thinking { align-self:flex-start; color:var(--muted); font-size:13px; }
  .thinking span { display:inline-block; animation:blink 1.4s infinite; }
  .thinking span:nth-child(2) { animation-delay:.2s; }
  .thinking span:nth-child(3) { animation-delay:.4s; }
  @keyframes blink { 0%,80%,100% { opacity:.2; } 40% { opacity:1; } }
  #inputRow { display:flex; gap:10px; padding:16px 24px 22px; border-top:1px solid #232833; }
  #q { flex:1; resize:none; background:var(--panel); border:1px solid #232833; border-radius:12px; color:var(--text); padding:12px 14px; font-size:14px; font-family:inherit; max-height:160px; }
  #q:focus { outline:none; border-color:var(--accent); }
  button { background:var(--accent); color:#06231f; border:none; border-radius:12px; padding:0 20px; font-weight:700; cursor:pointer; }
  button:disabled { opacity:.5; cursor:default; }
</style>
</head>
<body>
  <header>
    <div class="dot"></div>
    <h1>PhoneInfoga AI Assistant</h1>
    <div class="model" id="modelLabel"></div>
  </header>
  <div id="log"></div>
  <div id="inputRow">
    <textarea id="q" rows="1" placeholder="Ask about installing or using phoneinfoga..."></textarea>
    <button id="send">Send</button>
  </div>
<script>
const log = document.getElementById('log');
const q = document.getElementById('q');
const send = document.getElementById('send');
const modelLabel = document.getElementById('modelLabel');

fetch('/api/health').then(function (r) { return r.json(); }).then(function (d) {
  modelLabel.textContent = d.model ? ('model: ' + d.model) : '';
}).catch(function () {});

function addMessage(text, cls) {
  const div = document.createElement('div');
  div.className = 'msg ' + cls;
  div.textContent = text;
  log.appendChild(div);
  log.scrollTop = log.scrollHeight;
  return div;
}

function addVerification(container, verification) {
  if (!verification || !verification.length) return;
  const wrap = document.createElement('div');
  wrap.className = 'verify';
  verification.forEach(function (v) {
    const row = document.createElement('div');
    const statusSpan = document.createElement('span');
    statusSpan.className = 'status ' + v.status;
    statusSpan.textContent = v.status;
    const claimSpan = document.createElement('span');
    claimSpan.textContent = v.claim;
    row.appendChild(statusSpan);
    row.appendChild(claimSpan);
    wrap.appendChild(row);
  });
  container.appendChild(wrap);
}

async function ask() {
  const question = q.value.trim();
  if (!question) return;
  q.value = '';
  q.style.height = 'auto';
  send.disabled = true;
  addMessage(question, 'user');

  const thinking = document.createElement('div');
  thinking.className = 'thinking';
  thinking.innerHTML = 'thinking<span>.</span><span>.</span><span>.</span>';
  log.appendChild(thinking);
  log.scrollTop = log.scrollHeight;

  try {
    const res = await fetch('/api/ask', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ question: question })
    });
    const data = await res.json();
    thinking.remove();
    if (data.error) {
      addMessage(data.error, 'error');
    } else {
      const bubble = addMessage(data.answer, 'ai');
      addVerification(bubble, data.verification);
    }
  } catch (e) {
    thinking.remove();
    addMessage('Request failed: ' + e, 'error');
  } finally {
    send.disabled = false;
    q.focus();
  }
}

send.addEventListener('click', ask);
q.addEventListener('keydown', function (e) {
  if (e.key === 'Enter' && !e.shiftKey) {
    e.preventDefault();
    ask();
  }
});
q.addEventListener('input', function () {
  q.style.height = 'auto';
  q.style.height = Math.min(q.scrollHeight, 160) + 'px';
});
q.focus();
</script>
</body>
</html>
HTMLEOF
}

ai_gui_server_py() {
  cat <<'PYEOF'
import json
import subprocess
import sys
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

SCRIPT_PATH = sys.argv[1]
MODEL = sys.argv[2]
PORT = int(sys.argv[3])
TIMEOUT = int(sys.argv[4])
HTML_PATH = sys.argv[5]

with open(HTML_PATH, "r", encoding="utf-8") as f:
    PAGE = f.read()


class Handler(BaseHTTPRequestHandler):
    def _json(self, status, payload):
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/":
            body = PAGE.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        elif self.path == "/api/health":
            self._json(200, {"ok": True, "model": MODEL})
        else:
            self.send_error(404)

    def do_POST(self):
        if self.path != "/api/ask":
            self.send_error(404)
            return
        try:
            length = int(self.headers.get("Content-Length", 0))
            raw = self.rfile.read(length)
            data = json.loads(raw or b"{}")
            question = (data.get("question") or "").strip()
        except Exception:
            self._json(400, {"error": "invalid request"})
            return

        if not question:
            self._json(400, {"error": "empty question"})
            return

        try:
            proc = subprocess.run(
                ["bash", SCRIPT_PATH, "ai", question, "--json"],
                capture_output=True,
                text=True,
                timeout=TIMEOUT,
            )
        except subprocess.TimeoutExpired:
            self._json(504, {"error": "timed out waiting for the AI assistant"})
            return

        if proc.returncode != 0:
            msg = (proc.stderr or proc.stdout or "the ai assistant failed").strip()
            self._json(502, {"error": msg[-800:]})
            return

        try:
            result = json.loads(proc.stdout)
        except Exception:
            self._json(502, {"error": "could not parse the ai assistant's response"})
            return

        self._json(200, result)

    def log_message(self, fmt, *args):
        pass


def main():
    port = PORT
    httpd = None
    for _ in range(10):
        try:
            httpd = ThreadingHTTPServer(("127.0.0.1", port), Handler)
            break
        except OSError:
            port += 1
    if httpd is None:
        print("could not find a free port", file=sys.stderr)
        sys.exit(1)

    url = "http://127.0.0.1:%d/" % port
    print("AI assistant GUI: %s" % url)
    try:
        webbrowser.open(url)
    except Exception:
        pass

    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nshutting down")


if __name__ == "__main__":
    main()
PYEOF
}

ai_gui() {
  local port="${1:-8765}"
  command -v python3 >/dev/null 2>&1 || die "the web GUI needs python3 (standard library only, no extra packages)"

  ai_check_prereqs
  ai_resolve_script_path

  local html_file server_file server_timeout
  html_file="$(mktemp)"
  server_file="$(mktemp)"
  ai_gui_html > "$html_file"
  ai_gui_server_py > "$server_file"
  AI_GUI_HTML_FILE="$html_file"
  AI_GUI_SERVER_FILE="$server_file"

  server_timeout=$(( AI_TIMEOUT * 2 + 15 ))

  log "starting AI assistant GUI on $(colorize_text "http://127.0.0.1:${port}/" 2) (Ctrl+C to stop)"
  python3 "$server_file" "$AI_SCRIPT_PATH" "$AI_MODEL" "$port" "$server_timeout" "$html_file"
}

# ---- automatic failure diagnosis -------------------------------------------

# ai_try_autodiagnose ERROR_MSG -- called from die(). Best-effort only: a
# fast, silent, non-fatal probe; never blocks or changes the exit code of the
# original failure. Guarded by IN_AI_SUBCOMMAND to avoid recursing if the
# diagnosis attempt itself hits an error.
ai_try_autodiagnose() {
  local error_msg="$1"
  [ "${IN_AI_SUBCOMMAND}" = "1" ] && return 0
  [ "${PHONEINFOGA_AI_AUTODIAG:-1}" = "0" ] && return 0
  command -v curl >/dev/null 2>&1 || return 0

  AI_HOST="${PHONEINFOGA_AI_HOST:-http://localhost:11434}"
  AI_MODEL="${PHONEINFOGA_AI_MODEL:-hermes3}"
  AI_TIMEOUT="${PHONEINFOGA_AI_TIMEOUT:-120}"

  curl -fsS --max-time 1 "${AI_HOST}/api/tags" >/dev/null 2>&1 || return 0

  IN_AI_SUBCOMMAND=1
  printf '\n' >&2
  warn "asking the local AI assistant to diagnose this (set PHONEINFOGA_AI_AUTODIAG=0 to disable)"
  { ai_answer_question "The phoneinfoga.sh installer just failed with this error: \"${error_msg}\". Explain the likely cause and how to fix it." && ai_render_text; } >&2 2>&1 || true
  return 0
}

# ---------------------------------------------------------------------------
# Argument dispatch
# ---------------------------------------------------------------------------

ai_dispatch() {
  IN_AI_SUBCOMMAND=1
  AI_HOST="${PHONEINFOGA_AI_HOST:-http://localhost:11434}"
  AI_MODEL="${PHONEINFOGA_AI_MODEL:-hermes3}"
  AI_TIMEOUT="${PHONEINFOGA_AI_TIMEOUT:-120}"
  require curl

  if [ "${1:-}" = "gui" ]; then
    shift
    ai_gui "$@"
    return
  fi

  local args=() a
  for a in "$@"; do
    if [ "$a" = "--json" ]; then
      AI_JSON_OUTPUT=1
    else
      args+=("$a")
    fi
  done
  set -- "${args[@]}"

  ai_check_prereqs
  if [ "$#" -eq 0 ]; then
    ai_repl
  else
    ai_answer_question "$*"
    if [ "${AI_JSON_OUTPUT}" -eq 1 ]; then
      ai_render_json
    else
      ai_render_text
    fi
  fi
}

case "${1:-}" in
  ai)
    shift
    ai_dispatch "$@"
    ;;
  *)
    main "$@"
    ;;
esac
