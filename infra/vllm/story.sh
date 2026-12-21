#!/bin/sh
# The storyteller and the term writer. See README.md.
set -eu
exec vllm serve "$MODEL_STORY_ID" \
  --revision "$MODEL_STORY_REVISION" \
  --served-model-name "$MODEL_STORY_ID@$MODEL_STORY_REVISION" \
  --tensor-parallel-size "$VLLM_STORY_GPUS" \
  --max-model-len 32768 \
  --max-num-seqs 8 \
  --structured-outputs-config.backend auto \
  --tokenizer-mode deepseek_v4 \
  --enable-auto-tool-choice --tool-call-parser deepseek_v4
