#!/bin/sh
# The simulation maker. See README.md.
set -eu
exec vllm serve "$MODEL_MAKER_ID" \
  --revision "$MODEL_MAKER_REVISION" \
  --served-model-name "$MODEL_MAKER_ID@$MODEL_MAKER_REVISION" \
  --tensor-parallel-size "$VLLM_MAKER_GPUS" \
  --max-model-len 32768 \
  --max-num-seqs 8 \
  --structured-outputs-config.backend auto
