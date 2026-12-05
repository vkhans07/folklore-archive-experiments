"""Independent reload verification for the distilled adapter."""
import argparse
import hashlib
import json
import os
from pathlib import Path
os.environ.update(HF_HUB_OFFLINE='1',HF_HUB_DISABLE_TELEMETRY='1',TOKENIZERS_PARALLELISM='false')
import torch
from torch.nn.attention import sdpa_kernel,SDPBackend
from transformers import AutoModelForCausalLM,AutoTokenizer,BitsAndBytesConfig
from peft import PeftModel,prepare_model_for_kbit_training
import transformers.tokenization_utils as compat
from transformers import PreTrainedTokenizerBase
if not hasattr(compat,'PreTrainedTokenizerBase'):
    compat.PreTrainedTokenizerBase=PreTrainedTokenizerBase
from lmformatenforcer import JsonSchemaParser
from lmformatenforcer.integrations.transformers import build_transformers_prefix_allowed_tokens_fn
from safetensors.torch import load_file
from protocol import span_schema


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--root',type=Path,required=True);args=ap.parse_args()
    root=args.root;out=root/'student/distilled'
    report=json.loads((out/'report.json').read_text())
    if report['status'] not in ('benchmarking','completed'):raise ValueError('Training is incomplete')
    bundle=json.loads((root/'bundle.json').read_text())
    if not all((out/'benchmark'/d['doc_id']/'run.json').exists() for d in bundle['benchmark']):raise ValueError('Benchmark is incomplete')
    entry=next(x for x in json.loads((root.parent/'local-models/resolved_models.json').read_text())['models'] if x['alias']=='qwen3_8b')
    if report['revision']!=entry['revision']:raise ValueError('Base revision changed')
    weights_path=out/'adapter/adapter_model.safetensors'
    weights=load_file(weights_path)
    changed=sum(bool(torch.count_nonzero(v)) for k,v in weights.items() if 'lora_B' in k)
    if not changed:raise ValueError('LoRA B matrices are still zero')
    del weights
    torch.cuda.set_per_process_memory_fraction(.7)
    tok=AutoTokenizer.from_pretrained(entry['snapshot_path'],local_files_only=True)
    model=AutoModelForCausalLM.from_pretrained(entry['snapshot_path'],local_files_only=True,device_map={'':0},dtype=torch.bfloat16,attn_implementation='sdpa',quantization_config=BitsAndBytesConfig(load_in_4bit=True,bnb_4bit_quant_type='nf4',bnb_4bit_use_double_quant=True,bnb_4bit_compute_dtype=torch.bfloat16))
    model=prepare_model_for_kbit_training(model,use_gradient_checkpointing=False)
    for module in model.modules():
        if module.__class__.__name__.endswith('RMSNorm'):module.to(torch.bfloat16)
    model.get_input_embeddings().to(torch.bfloat16);model.get_output_embeddings().to(torch.bfloat16)
    model=PeftModel.from_pretrained(model,out/'adapter',is_trainable=False).eval()
    checks=[]
    # Only completed generations can be compared exactly: wall-clock cutoffs vary.
    for doc in bundle['benchmark']:
        directory=out/'benchmark'/doc['doc_id']
        run=json.loads((directory/'run.json').read_text())
        if not run.get('eos'):continue
        prompt=tok.apply_chat_template([{'role':'system','content':bundle['span_system']},{'role':'user','content':doc['line_user']}],tokenize=False,add_generation_prompt=True,enable_thinking=False)
        ids=tok(prompt,add_special_tokens=False,return_tensors='pt').to('cuda')
        prefix=build_transformers_prefix_allowed_tokens_fn(tok,JsonSchemaParser(span_schema(doc['prepared'],bundle['labels'])))
        with torch.inference_mode(),sdpa_kernel([SDPBackend.FLASH_ATTENTION,SDPBackend.EFFICIENT_ATTENTION]):
            generated=model.generate(**ids,max_new_tokens=4096,max_time=180,do_sample=False,prefix_allowed_tokens_fn=prefix,pad_token_id=tok.pad_token_id)
        text=tok.decode(generated[0,ids['input_ids'].shape[1]:],skip_special_tokens=True)
        same=text==(directory/'response.txt').read_text()
        checks.append({'doc_id':doc['doc_id'],'raw_response_identical':same})
        if not same:raise ValueError('Reload prediction differs')
    if not checks:raise ValueError('No completed generations to verify')
    result={'status':'passed','nonzero_lora_B_matrices':changed,'adapter_sha256':hashlib.sha256(weights_path.read_bytes()).hexdigest(),'checks':checks}
    (out/'reload_verification.json').write_text(json.dumps(result,indent=2));print(json.dumps(result))


if __name__=='__main__':
    main()
