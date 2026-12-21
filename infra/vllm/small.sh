#!/bin/sh
# The architect, the sanitizer and the comparator. See README.md.
set -eu
exec vllm serve "$MODEL_SMALL_ID" \
  --revision "$MODEL_SMALL_REVISION" \
  --served-model-name "$MODEL_SMALL_ID@$MODEL_SMALL_REVISION" \
  --tensor-parallel-size "$VLLM_SMALL_GPUS" \
  --max-model-len 32768 \
  --max-num-seqs 8 \
  --structured-outputs-config.backend auto \
  --tokenizer-mode mistral --config-format mistral --load-format mistral \
  --limit-mm-per-prompt '{"image": 0}'
