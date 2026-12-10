"""Two-GPU Qwen32 QLoRA distillation with independent evaluation entry point."""
import argparse
import hashlib
import importlib.metadata
import json
import math
import os
from pathlib import Path
import time
os.environ.update(HF_HUB_OFFLINE='1',HF_HUB_DISABLE_TELEMETRY='1',WANDB_DISABLED='true',TOKENIZERS_PARALLELISM='false')
import torch
from datasets import Dataset
from peft import LoraConfig,PeftModel,get_peft_model,prepare_model_for_kbit_training
from transformers import AutoModelForCausalLM,AutoTokenizer,BitsAndBytesConfig,Trainer,TrainingArguments,TrainerCallback,set_seed
import transformers.tokenization_utils as compat
from transformers import PreTrainedTokenizerBase
if not hasattr(compat,'PreTrainedTokenizerBase'):
    compat.PreTrainedTokenizerBase=PreTrainedTokenizerBase
from lmformatenforcer import JsonSchemaParser
from lmformatenforcer.integrations.transformers import build_transformers_prefix_allowed_tokens_fn
from protocol import span_schema,validate_spans


def save(path,value):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(value,ensure_ascii=False,indent=2))


class Collator:
    def __init__(self,pad):self.pad=pad
    def __call__(self,rows):
        n=max(len(r['input_ids']) for r in rows)
        return {key:torch.tensor([r[key]+[fill]*(n-len(r[key])) for r in rows])
                for key,fill in [('input_ids',self.pad),('attention_mask',0),('labels',-100)]}




class FiniteGradientCallback(TrainerCallback):
    def on_substep_end(self,args,state,control,**kwargs):
        torch.cuda.empty_cache()

    def on_step_end(self,args,state,control,**kwargs):
        torch.cuda.empty_cache()

    def on_pre_optimizer_step(self,args,state,control,model=None,**kwargs):
        for name,parameter in model.named_parameters():
            if parameter.grad is not None and not bool(torch.isfinite(parameter.grad).all()):
                raise FloatingPointError('Non-finite adapter gradient in '+name)


class AnswerOnlyTrainer(Trainer):
    """Compute the same masked causal loss without allocating prompt-token logits."""
    def compute_loss(self,model,inputs,return_outputs=False,num_items_in_batch=None):
        labels=inputs['labels']
        if labels.shape[0]!=1:
            raise ValueError('Answer-only pilot requires microbatch size one')
        count=int((labels[0]!=-100).sum())
        if not count or bool((labels[0,-count:]==-100).any()):
            raise ValueError('Expected a contiguous supervised answer suffix')
        outputs=model(input_ids=inputs['input_ids'],attention_mask=inputs['attention_mask'],logits_to_keep=count+1)
        targets=labels[0,-count:].to(outputs.logits.device)
        loss=torch.nn.functional.cross_entropy(outputs.logits[0,:-1].float(),targets,reduction='sum')
        denominator=num_items_in_batch if num_items_in_batch is not None else targets.numel()
        loss=loss/torch.as_tensor(denominator,device=loss.device)
        if not bool(torch.isfinite(loss)):
            raise FloatingPointError('Non-finite supervised loss: '+str({'answer_tokens':count,'finite_logits':bool(torch.isfinite(outputs.logits).all()),'denominator':float(torch.as_tensor(denominator))}))
        return (loss,outputs) if return_outputs else loss


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--root',type=Path,required=True)
    ap.add_argument('--mode',choices=['base','train','evaluate'],required=True)
    ap.add_argument('--model',default='qwen3_8b')
    ap.add_argument('--output-name')
    ap.add_argument('--max-seconds',type=int,default=180)
    ap.add_argument('--max-new-tokens',type=int,default=4096)
    ap.add_argument('--doc-id')
    ap.add_argument('--train-only',action='store_true')
    ap.add_argument('--max-steps',type=int,default=-1)
    args=ap.parse_args()
    root=args.root
    bundle=json.loads((root/'bundle.json').read_text())
    entry=next(m for m in json.loads((root.parent/'local-models/resolved_models.json').read_text())['models'] if m['alias']==args.model)
    if args.model!='qwen3_32b':raise ValueError('This isolated runner requires Qwen3-32B')
    out=root/'student'/(args.output_name or ('base' if args.mode=='base' else 'distilled'))
    out.mkdir(parents=True,exist_ok=True)
    if args.mode=='train' and (out/'report.json').exists():
        raise FileExistsError('Preserve existing training attempt; use a fresh output name')
    if torch.cuda.device_count() not in (1,2):raise RuntimeError('Select one or two GPUs')
    for device in range(torch.cuda.device_count()):
        torch.cuda.set_per_process_memory_fraction(.7,device)
        if torch.cuda.mem_get_info(device)[0]<30*1024**3:
            raise RuntimeError('Insufficient shared GPU memory headroom')
    set_seed(42)
    tok=AutoTokenizer.from_pretrained(entry['snapshot_path'],local_files_only=True)
    def prompt(doc):
        return tok.apply_chat_template([{'role':'system','content':bundle['span_system']},{'role':'user','content':doc['line_user']}],tokenize=False,add_generation_prompt=True,enable_thinking=False)
    model=AutoModelForCausalLM.from_pretrained(entry['snapshot_path'],local_files_only=True,device_map={'':0} if torch.cuda.device_count()==1 else 'balanced',max_memory={device:'20GiB' for device in range(torch.cuda.device_count())},dtype=torch.bfloat16,attn_implementation='sdpa',quantization_config=BitsAndBytesConfig(load_in_4bit=True,bnb_4bit_quant_type='nf4',bnb_4bit_use_double_quant=True,bnb_4bit_compute_dtype=torch.bfloat16))
    if not hasattr(model,'hf_device_map'):
        model.hf_device_map={'':0}
    if any(str(device) in ('cpu','disk') for device in model.hf_device_map.values()):
        raise RuntimeError('Training requires GPU-resident weights')
    model=prepare_model_for_kbit_training(model,use_gradient_checkpointing=args.mode=='train')
    for module in model.modules():
        if module.__class__.__name__.endswith('RMSNorm'):
            module.to(torch.bfloat16)
    model.get_input_embeddings().to(torch.bfloat16)
    model.get_output_embeddings().to(torch.bfloat16)
    if args.mode=='evaluate':
        model=PeftModel.from_pretrained(model,out/'adapter',is_trainable=False)
    report={'attention_kernel':'flash_or_efficient_only','embedding_and_norm_weight_dtype':'bfloat16','mode':args.mode,'status':'loaded','base_model':entry['id'],'revision':entry['revision'],'thinking':False,'quantization':'NF4','seed':42,
        'runner_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),'bundle_sha256':hashlib.sha256((root/'bundle.json').read_bytes()).hexdigest(),'benchmark_references_included':False,'versions':{p:importlib.metadata.version(p) for p in ['torch','transformers','peft','bitsandbytes','lm-format-enforcer']}}
    if args.mode=='evaluate':
        report=json.loads((out/'report.json').read_text())
        report['inference_runner_sha256']=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
        data=json.loads((root/'student_dataset.json').read_text())
        model.eval()
        model.config.use_cache=False
        probe=tok('Folklore source annotation.',return_tensors='pt').to('cuda:0')
        with torch.inference_mode():
            actual=model(**probe).logits[0,-1].float().cpu()
        expected=torch.load(out/'reload_probe.pt',map_location='cpu',weights_only=True)
        if not torch.allclose(actual,expected,atol=.02,rtol=.001):
            # Trainer can leave Accelerate's BF16 autocast wrapper on forward.
            raw_difference=float((actual-expected).abs().max())
            with torch.inference_mode(), torch.autocast("cuda",dtype=torch.bfloat16):
                actual=model(**probe).logits[0,-1].float().cpu()
            print("Reload probe maximum differences, default and BF16 autocast:",
                  raw_difference,float((actual-expected).abs().max()),flush=True)
        identical=torch.equal(actual,expected)
        difference=float((actual-expected).abs().max())
        if not torch.allclose(actual,expected,atol=.02,rtol=.001):
            raise ValueError('Fresh adapter reload logits differ beyond tolerance')
        save(out/'reload_verification.json',{'passed':True,'logits_identical':identical,'max_abs_logit_difference':difference})
    report['runtime_limit_seconds']=args.max_seconds
    report['answer_token_limit']=args.max_new_tokens
    report['document_filter']=args.doc_id
    report['generation_protocol_version']=2
    report['maximum_annotation_count']=256
    if args.mode=='train':
        data=json.loads((root/'student_dataset.json').read_text())
        report['dataset_sha256']=hashlib.sha256((root/'student_dataset.json').read_bytes()).hexdigest()
        report.update(train_documents=len(data['train']),silver_validation_documents=len(data['validation']),epochs=3,learning_rate=2e-4,lora_rank=8)
        encoded=[]
        for item in data['train']:
            doc=item['document']
            prefix=tok(prompt(doc),add_special_tokens=False)['input_ids']
            answer=tok(json.dumps(item['target'],ensure_ascii=False,separators=(',',':'))+tok.eos_token,add_special_tokens=False)['input_ids']
            ids=prefix+answer
            if len(ids)>16384:raise ValueError('SFT example exceeds budget; refusing truncation')
            encoded.append({'input_ids':ids,'attention_mask':[1]*len(ids),'labels':[-100]*len(prefix)+answer})
        report['max_training_tokens']=max(len(x['input_ids']) for x in encoded)
        model=get_peft_model(model,LoraConfig(r=8,lora_alpha=16,lora_dropout=.05,bias='none',task_type='CAUSAL_LM',target_modules=['q_proj','k_proj','v_proj','o_proj','gate_proj','up_proj','down_proj']))
        report['trainable_parameters'],report['total_parameters']=model.get_nb_trainable_parameters()
        model.config.use_cache=False
        model.train()
        set_seed(42)
        report['status']='training'
        save(out/'report.json',report)
        trainer=AnswerOnlyTrainer(model=model,callbacks=[FiniteGradientCallback()],train_dataset=Dataset.from_list(encoded),data_collator=Collator(tok.pad_token_id),args=TrainingArguments(output_dir=str(out/'trainer'),per_device_train_batch_size=1,gradient_accumulation_steps=4,num_train_epochs=3,max_steps=args.max_steps,learning_rate=2e-4,warmup_steps=2,bf16=True,activation_checkpointing=True,optim='paged_adamw_8bit',logging_steps=1,save_strategy='epoch',save_total_limit=2,report_to=[],seed=42,dataloader_num_workers=0,max_grad_norm=1.0))
        started=time.monotonic()
        from torch.nn.attention import sdpa_kernel,SDPBackend
        with sdpa_kernel([SDPBackend.FLASH_ATTENTION,SDPBackend.EFFICIENT_ATTENTION]):
            result=trainer.train()
        if not math.isfinite(result.training_loss):raise RuntimeError('Non-finite SFT loss')
        report.update(training_seconds=time.monotonic()-started,training_loss=result.training_loss)
        model.save_pretrained(out/'adapter')
        tok.save_pretrained(out/'adapter')
        report.update(status='trained',device_map={k:str(v) for k,v in model.hf_device_map.items()})
        save(out/'report.json',report)
        if args.train_only:
            model.eval()
            model.config.use_cache=False
            probe=tok('Folklore source annotation.',return_tensors='pt').to('cuda:0')
            with torch.inference_mode():
                logits=model(**probe).logits[0,-1].float().cpu()
            torch.save(logits,out/'reload_probe.pt')
            return
    model.eval()
    model.config.use_cache=True
    report['status']='benchmarking'
    save(out/'report.json',report)
    def generate(doc,dest):
        dest.mkdir(parents=True,exist_ok=True)
        ids=tok(prompt(doc),add_special_tokens=False,return_tensors='pt').to('cuda')
        if ids['input_ids'].shape[1]+args.max_new_tokens>model.config.max_position_embeddings:
            raise ValueError('Full input exceeds native context; no truncation')
        parser=JsonSchemaParser(span_schema(doc['prepared'],bundle['labels']))
        prefix=build_transformers_prefix_allowed_tokens_fn(tok,parser)
        started=time.monotonic()
        from torch.nn.attention import sdpa_kernel,SDPBackend
        with torch.inference_mode(), torch.autocast("cuda", dtype=torch.bfloat16), sdpa_kernel([SDPBackend.FLASH_ATTENTION,SDPBackend.EFFICIENT_ATTENTION]):
            output=model.generate(**ids,max_new_tokens=args.max_new_tokens,max_time=args.max_seconds,do_sample=False,prefix_allowed_tokens_fn=prefix,pad_token_id=tok.pad_token_id)
        continuation=output[0,ids['input_ids'].shape[1]:]
        raw=tok.decode(continuation,skip_special_tokens=True)
        (dest/'response.txt').write_text(raw)
        eos=model.generation_config.eos_token_id
        ended=int(continuation[-1]) in (eos if isinstance(eos,list) else [eos])
        row={'doc_id':doc['doc_id'],'model':args.mode,'input_tokens':ids['input_ids'].shape[1],'output_tokens':len(continuation),'eos':ended,'latency_seconds':time.monotonic()-started,'structural_evidence_valid':False}
        try:
            if not ended:raise ValueError('Generation cutoff')
            spans,converted=validate_spans(raw,doc['prepared'],bundle['labels'])
            save(dest/'spans.json',spans);save(dest/'predictions.json',converted)
            row.update(structural_evidence_valid=True,annotation_count=len(spans['annotations']))
        except Exception as exc:row['error']=str(exc)
        save(dest/'run.json',row)
        print(json.dumps(row),flush=True)
        torch.cuda.empty_cache()
    for doc in bundle['benchmark']:
        if args.doc_id and doc['doc_id']!=args.doc_id:continue
        generate(doc,out/'benchmark'/doc['doc_id'])
    if args.mode == 'base':
        data=json.loads((root/'student_dataset.json').read_text())
    if 'validation' in data:
        for item in data['validation']:
            generate(item['document'],out/'silver_validation'/item['document']['doc_id'])
    report.update(status='completed',peak_gpu_mib=torch.cuda.max_memory_allocated()/1024**2)
    save(out/'report.json',report)


if __name__=='__main__':
    main()
