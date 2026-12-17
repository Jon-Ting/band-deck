#!/usr/bin/env bash
# Start Band-Deck with one AI provider.
# Usage: ./scripts/serve.sh [gemini|groq|openrouter|nvidia|off] [--check]

set -euo pipefail

cd "$(dirname "$0")/.."

if [ -f .env ]; then
  set -a
  # shellcheck disable=SC1091
  . ./.env
  set +a
fi

provider="${BAND_DECK_AI_PROVIDER:-gemini}"
check_only=0
for arg in "$@"; do
  case "$arg" in
    --check) check_only=1 ;;
    -h|--help) sed -n '2,3p' "$0"; exit 0 ;;
    *) provider="$arg" ;;
  esac
done

mode="${BAND_DECK_AI_MODE:-assist}"

case "$provider" in
  gemini)
    base_url="https://generativelanguage.googleapis.com/v1beta/openai"
    api_key="${GEMINI_API_KEY:-}"
    model="${BAND_DECK_GEMINI_MODEL:-gemini-3.5-flash-lite}"
    ;;
  groq)
    base_url="https://api.groq.com/openai/v1"
    api_key="${GROQ_TEST_API_KEY:-}"
    model="${BAND_DECK_GROQ_MODEL:-openai/gpt-oss-120b}"
    ;;
  openrouter)
    base_url="https://openrouter.ai/api/v1"
    api_key="${OPENROUTER_API_KEY:-}"
    model="${BAND_DECK_OPENROUTER_MODEL:-openrouter/free}"
    ;;
  nvidia)
    base_url="https://integrate.api.nvidia.com/v1"
    api_key="${NVIDIA_API_KEY:-${NVIDIA_NIM_API_KEY:-}}"
    model="${BAND_DECK_NVIDIA_MODEL:-nvidia/nemotron-3.5-lightning-30b-a3b}"
    ;;
  off)
    mode="off"
    base_url=""
    api_key=""
    model=""
    ;;
  *)
    echo "Unknown provider: $provider. Use gemini, groq, openrouter, nvidia, or off." >&2
    exit 2
    ;;
esac

if [ "$mode" != "off" ] && [ -z "$api_key" ]; then
  echo "No API key found for $provider. Export the provider key in this shell first." >&2
  exit 1
fi

export BAND_DECK_AI_MODE="$mode"
if [ "$mode" != "off" ]; then
  export BAND_DECK_AI_BASE_URL="$base_url"
  export BAND_DECK_AI_API_KEY="$api_key"
  export BAND_DECK_AI_MODEL="$model"
else
  unset BAND_DECK_AI_BASE_URL BAND_DECK_AI_API_KEY BAND_DECK_AI_MODEL || true
fi

if [ "$check_only" = "1" ]; then
  if [ -n "$api_key" ]; then key_state="yes"; else key_state="no"; fi
  echo "mode=$mode provider=$provider base_url=${base_url:-none} model=${model:-none} key_set=$key_state"
  exit 0
fi

# --no-env-file: .env is already loaded above, so uv should not read it again.
# FLASK_SKIP_DOTENV=1 stops Flask from printing "Tip: ... install python-dotenv".
# It is safe: this script already loaded .env into the environment.
export FLASK_SKIP_DOTENV=1
exec uv run --no-env-file python src/main.py
