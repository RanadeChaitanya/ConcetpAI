#!/bin/sh
# The reviewer. See README.md.
set -eu
exec vllm serve "$MODEL_REVIEW_ID" \
  --revision "$MODEL_REVIEW_REVISION" \
  --served-model-name "$MODEL_REVIEW_ID@$MODEL_REVIEW_REVISION" \
  --tensor-parallel-size "$VLLM_REVIEW_GPUS" \
  --max-model-len 65536 \
  --max-num-seqs 8 \
  --structured-outputs-config.backend auto \
  --tokenizer-mode mistral --config-format mistral --load-format mistral \
  --enable-auto-tool-choice --tool-call-parser mistral
