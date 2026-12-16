#!/usr/bin/env bash
# Run inside a prepared vLLM container; expose 8000/http, never 8001.
set -eu
: "${RUNPOD_API_KEY:?Set a Pod lifecycle API key}"
: "${RUNPOD_POD_ID:?RunPod Pod ID is required}"
: "${MCCODE_INFERENCE_KEY:?Set the gateway inference key}"
cd "$(dirname "$0")"
if [ "$RUNPOD_POD_ID" = '__MCCODE_DISCOVER__' ]; then
  : "${RUNPOD_POD_NAME:?RunPod Pod name is required for identity discovery}"
  RUNPOD_POD_ID="$(python3 runpod_resolve_pod_id.py "$RUNPOD_POD_NAME")"
  export RUNPOD_POD_ID
fi
python3 runpod_gateway.py &
gateway_pid=$!
vllm serve "${MODEL_ID:-prithivMLmods/Qwen3-VL-30B-A3B-Instruct-abliterated-v1}" \
  --host 127.0.0.1 --port 8001 --dtype bfloat16 \
  --max-model-len "${MCCODE_MAX_MODEL_LEN:-131072}" --max-num-seqs "${MCCODE_MAX_NUM_SEQS:-2}" --gpu-memory-utilization 0.90 --enforce-eager \
  --limit-mm-per-prompt "{\"image\":${MCCODE_MAX_IMAGES:-4},\"video\":0}" \
  --mm-processor-kwargs '{"max_pixels":1048576}' \
  --enable-auto-tool-choice --tool-call-parser "${MCCODE_TOOL_CALL_PARSER:-qwen3_json}" &
model_pid=$!
cleanup() {
  trap - EXIT INT TERM
  # Reuse the gateway's fixed Pod identity and stop implementation; never log keys.
  kill "$gateway_pid" "$model_pid" 2>/dev/null || true
  # Keep retrying after process failure, including during control-plane outages.
  until python3 -c 'import asyncio; from runpod_gateway import stop_pod; raise SystemExit(0 if asyncio.run(stop_pod()) else 1)'; do
    sleep 15
  done
}
trap cleanup EXIT INT TERM
wait -n "$gateway_pid" "$model_pid"
