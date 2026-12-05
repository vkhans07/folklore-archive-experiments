"""Download a pinned public LayoutLM snapshot without remote code."""
import json
import os
from pathlib import Path
os.environ['HF_HUB_OFFLINE']='0'
os.environ['HF_HUB_DISABLE_TELEMETRY']='1'
from huggingface_hub import HfApi,snapshot_download


def main():
    root=Path(__file__).resolve().parent
    info=HfApi().model_info('microsoft/layoutlm-base-uncased')
    files={f.rfilename for f in info.siblings}
    if 'model.safetensors' not in files:raise ValueError('Safe weight file unavailable')
    path=snapshot_download('microsoft/layoutlm-base-uncased',revision=info.sha,
        allow_patterns=['config.json','model.safetensors','tokenizer.json','tokenizer_config.json','special_tokens_map.json','vocab.txt'])
    result={'id':'microsoft/layoutlm-base-uncased','revision':info.sha,'snapshot_path':path,'trust_remote_code':False}
    (root/'layoutlm_model.json').write_text(json.dumps(result,indent=2));print(json.dumps(result))


if __name__=='__main__':
    main()
