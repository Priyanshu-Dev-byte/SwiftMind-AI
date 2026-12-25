#!/bin/sh
# Idempotent Ollama model initializer for SwiftMind AI.
# Pulls the embedding model (always) and optionally pulls the local LLM model.
set -eu

OLLAMA_HOST="${OLLAMA_BASE_URL:-http://ollama:11434}"
EMBED_MODEL="${OLLAMA_EMBED_MODEL:-nomic-embed-text}"
LLM_MODEL="${OLLAMA_LLM_MODEL:-qwen2.5:1.5b}"
LLM_PROVIDER="${LLM_PROVIDER:-gemini}"
PULL_LLM="${OLLAMA_PULL_LLM:-false}"

echo "[ollama-init] Waiting for Ollama API at ${OLLAMA_HOST}..."
MAX_RETRIES=60
COUNT=0
until curl -sf "${OLLAMA_HOST}/api/tags" > /dev/null 2>&1; do
    COUNT=$((COUNT + 1))
    if [ "${COUNT}" -ge "${MAX_RETRIES}" ]; then
        echo "[ollama-init] ERROR: Ollama did not become ready after ${MAX_RETRIES} attempts."
        exit 1
    fi
    sleep 2
done
echo "[ollama-init] Ollama API is reachable."

model_exists() {
    TARGET="$1"
    curl -sf "${OLLAMA_HOST}/api/tags" | grep -q "\"name\":\"${TARGET}"
}

pull_model() {
    TARGET="$1"
    if model_exists "${TARGET}"; then
        echo "[ollama-init] Model '${TARGET}' already present — skipping pull."
        return 0
    fi
    echo "[ollama-init] Pulling model '${TARGET}'..."
    curl -sf -X POST "${OLLAMA_HOST}/api/pull" \
        -H "Content-Type: application/json" \
        -d "{\"name\":\"${TARGET}\",\"stream\":false}" > /dev/null
    echo "[ollama-init] Model '${TARGET}' pulled successfully."
}

pull_model "${EMBED_MODEL}"

if [ "${LLM_PROVIDER}" = "ollama" ] || [ "${PULL_LLM}" = "true" ]; then
    pull_model "${LLM_MODEL}"
else
    echo "[ollama-init] Skipping local LLM pull (LLM_PROVIDER=${LLM_PROVIDER}, OLLAMA_PULL_LLM=${PULL_LLM})."
fi

echo "[ollama-init] Model initialization complete."
