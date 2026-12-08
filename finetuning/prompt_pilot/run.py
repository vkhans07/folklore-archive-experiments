"""Standalone offline paired inference. No reference labels; existing shared GPU jobs are untouched."""
import argparse,hashlib,importlib.metadata,json,os,time
from pathlib import Path
os.environ.update(HF_HUB_OFFLINE='1',HF_HUB_DISABLE_TELEMETRY='1',WANDB_DISABLED='true',TOKENIZERS_PARALLELISM='false')
import torch
from transformers import AutoConfig,AutoModelForCausalLM,AutoTokenizer,BitsAndBytesConfig,set_seed,PreTrainedTokenizerBase
from peft import prepare_model_for_kbit_training
import transformers.tokenization_utils as compat
if not hasattr(compat,'PreTrainedTokenizerBase'):compat.PreTrainedTokenizerBase=PreTrainedTokenizerBase
from lmformatenforcer import JsonSchemaParser
from lmformatenforcer.integrations.transformers import build_transformers_prefix_allowed_tokens_fn
from protocol import span_schema,validate_spans

def save(path,obj):
    path.parent.mkdir(parents=True,exist_ok=True);path.write_text(json.dumps(obj,ensure_ascii=False,indent=2))
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--root',type=Path,required=True);args=ap.parse_args();root=args.root
    bundle=json.loads((root/'requests.json').read_text());out=root/'results'
    if (out/'report.json').exists():raise FileExistsError('Preserve the completed/failed run; choose a new directory to retry')
    if torch.cuda.device_count()!=1:raise ValueError('Select exactly one GPU')
    torch.cuda.set_per_process_memory_fraction(.45);set_seed(42)
    entry=next(x for x in json.loads((root.parent/'local-models/resolved_models.json').read_text())['models'] if x['alias']==bundle['model_alias'])
    tok=AutoTokenizer.from_pretrained(entry['snapshot_path'],local_files_only=True);cfg=AutoConfig.from_pretrained(entry['snapshot_path'],local_files_only=True)
    requests=[]
    for i,doc in enumerate(bundle['documents']):
        conditions=bundle['conditions'] if i%2==0 else list(reversed(bundle['conditions']))
        for condition in conditions:
            messages=[{'role':'system','content':bundle['system']}]
            if condition=='revised_two_shot':
                for demo in bundle['demonstrations']:messages.extend([{'role':'user','content':demo['user']},{'role':'assistant','content':demo['assistant']}])
            messages.append({'role':'user','content':doc['line_user']})
            prompt=tok.apply_chat_template(messages,tokenize=False,add_generation_prompt=True,enable_thinking=False)
            tokens=tok(prompt,add_special_tokens=False)['input_ids']
            if len(tokens)+bundle['max_new_tokens']>cfg.max_position_embeddings:raise ValueError('Context budget exceeded; refusing truncation')
            requests.append((condition,doc,tokens,hashlib.sha256(prompt.encode()).hexdigest()))
    report={'status':'preflight_passed','model':entry,'requests_sha256':sha(root/'requests.json'),'runner_sha256':sha(Path(__file__)),'expected_requests':len(requests),'conditions':bundle['conditions'],'memory_fraction':.45,'native_config_max_positions':cfg.max_position_embeddings,'max_prompt_tokens':max(len(x[2]) for x in requests),'thinking':False,'quantization':'NF4','compute':'BF16','seed':42,'answer_cap':bundle['max_new_tokens'],'seconds_cap':bundle['max_seconds'],'reference_annotations_included':False,'versions':{k:importlib.metadata.version(k) for k in ['torch','transformers','peft','bitsandbytes','lm-format-enforcer']}}
    save(out/'report.json',report);print(json.dumps(report),flush=True)
    model=AutoModelForCausalLM.from_pretrained(entry['snapshot_path'],local_files_only=True,device_map={'':0},dtype=torch.bfloat16,attn_implementation='sdpa',quantization_config=BitsAndBytesConfig(load_in_4bit=True,bnb_4bit_quant_type='nf4',bnb_4bit_use_double_quant=True,bnb_4bit_compute_dtype=torch.bfloat16))
    model=prepare_model_for_kbit_training(model,use_gradient_checkpointing=False)
    for module in model.modules():
        if module.__class__.__name__.endswith('RMSNorm'):module.to(torch.bfloat16)
    model.get_input_embeddings().to(torch.bfloat16);model.get_output_embeddings().to(torch.bfloat16);model.eval();model.config.use_cache=True
    report['status']='running';save(out/'report.json',report)
    from torch.nn.attention import sdpa_kernel,SDPBackend
    for condition,doc,tokens,prompt_sha in requests:
        if torch.cuda.mem_get_info()[0]<3*1024**3:raise RuntimeError('Global GPU headroom fell below 3 GiB; stopping own experiment')
        dest=out/condition/doc['split']/doc['doc_id'];dest.mkdir(parents=True,exist_ok=True)
        prefix=build_transformers_prefix_allowed_tokens_fn(tok,JsonSchemaParser(span_schema(doc['prepared'],bundle['labels'])))
        ids=torch.tensor([tokens],device='cuda');started=time.monotonic()
        with torch.inference_mode(),sdpa_kernel([SDPBackend.FLASH_ATTENTION,SDPBackend.EFFICIENT_ATTENTION]):
            generated=model.generate(input_ids=ids,attention_mask=torch.ones_like(ids),max_new_tokens=bundle['max_new_tokens'],max_time=bundle['max_seconds'],do_sample=False,prefix_allowed_tokens_fn=prefix,pad_token_id=tok.pad_token_id)
        continuation=generated[0,ids.shape[1]:];raw=tok.decode(continuation,skip_special_tokens=True);(dest/'response.txt').write_text(raw)
        eos=model.generation_config.eos_token_id;ended=int(continuation[-1]) in (eos if isinstance(eos,list) else [eos])
        row={'doc_id':doc['doc_id'],'split':doc['split'],'condition':condition,'prompt_sha256':prompt_sha,'input_tokens':len(tokens),'output_tokens':len(continuation),'latency_seconds':time.monotonic()-started,'eos':ended,'structural_evidence_valid':False}
        try:
            if not ended:raise ValueError('Generation cutoff')
            spans,converted=validate_spans(raw,doc['prepared'],bundle['labels']);save(dest/'spans.json',spans);save(dest/'predictions.json',converted);row.update(structural_evidence_valid=True,annotations=len(spans['annotations']))
        except Exception as exc:row['error']=str(exc)
        save(dest/'run.json',row);print(json.dumps(row),flush=True)
        del generated,continuation,ids;torch.cuda.empty_cache()
    report.update(status='completed',peak_gpu_allocated_mib=torch.cuda.max_memory_allocated()/1024**2);save(out/'report.json',report)
if __name__=='__main__':main()
