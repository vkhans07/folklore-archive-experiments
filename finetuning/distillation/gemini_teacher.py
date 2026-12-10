"""Budgeted Gemini teacher. Source data only; references are loaded in a separate scorer."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import fcntl
import hashlib
import json
import os
import threading
import time
from urllib.request import Request,urlopen
from folklore_eval.settings import model_settings
from folklore_eval.validation import parse_response
from .prepare import OUT,save
from .protocol import validate_spans


def post(model,method,body):
    req=Request('https://generativelanguage.googleapis.com/v1beta/models/'+model+':'+method,
        data=json.dumps(body).encode(),headers={'Content-Type':'application/json',
        'x-goog-api-key':os.getenv('GEMINI_API_KEY') or os.getenv('GOOGLE_API_KEY')},method='POST')
    with urlopen(req,timeout=600) as response:
        return json.load(response)


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--phase',choices=['benchmark','corpus'],required=True)
    ap.add_argument('--doc')
    ap.add_argument('--workers',type=int,choices=range(1,9),default=3)
    args=ap.parse_args()
    model_settings()
    bundle=json.loads((OUT/'bundle.json').read_text())
    if args.phase=='corpus' and not json.loads((OUT/'benchmark_gate.json').read_text())['passed']:
        raise ValueError('Teacher quality gate has not passed')
    lockfile=(OUT/'teacher.lock').open('w')
    fcntl.flock(lockfile,fcntl.LOCK_EX|fcntl.LOCK_NB)
    ledger_path=OUT/'budget.json'
    ledger=json.loads(ledger_path.read_text()) if ledger_path.exists() else {'cap_usd':10,'entries':{},'rates_per_million':bundle['price_per_million']}
    mutex=threading.Lock()
    tasks=[(d,c) for d in bundle[args.phase] if not args.doc or args.doc in d['doc_id']
           for c in (['raw','line'] if args.phase=='benchmark' else ['line'])]
    def call(task):
        doc,condition=task
        directory=OUT/'teacher'/args.phase/condition/doc['doc_id']
        path=directory/'run.json'
        system=bundle['raw_system'] if condition=='raw' else bundle['span_system']
        user=doc['raw_user'] if condition=='raw' else doc['line_user']
        body={'systemInstruction':{'parts':[{'text':system}]},
              'contents':[{'role':'user','parts':[{'text':user}]}],
              'generationConfig':{'maxOutputTokens':bundle.get('teacher_max_output_tokens',32768),'responseMimeType':'application/json',
                                  'thinkingConfig':{'thinkingLevel':bundle['teacher_thinking_level']}}}
        if 'teacher_temperature' in bundle:
            body['generationConfig']['temperature']=bundle['teacher_temperature']
        identity=hashlib.sha256(json.dumps({'model':bundle['teacher_model'],'body':body},sort_keys=True).encode()).hexdigest()
        if path.exists():
            old=json.loads(path.read_text())
            if old['identity']!=identity:raise ValueError('Teacher request identity changed')
            print('RETAIN '+condition+' '+doc['doc_id'],flush=True)
            return
        count=post(bundle['teacher_model'],'countTokens',{'generateContentRequest':{
            'model':'models/'+bundle['teacher_model'],'systemInstruction':body['systemInstruction'],'contents':body['contents']}})['totalTokens']
        # Conservative output reservation is larger than the configured generation cap.
        reserve=((count*1.1+100)*.75+65536*3.75)/1e6
        with mutex:
            if identity in ledger['entries']:raise ValueError('Uncertain prior request: inspect ledger before retry')
            if sum(x['accounted_usd'] for x in ledger['entries'].values())+reserve>ledger['cap_usd']:
                raise ValueError('Teacher budget cap reached')
            ledger['entries'][identity]={'status':'reserved','accounted_usd':reserve,'doc_id':doc['doc_id'],'condition':condition,'phase':args.phase}
            save(ledger_path,ledger)
        directory.mkdir(parents=True,exist_ok=True)
        save(directory/'request.json',{'model':bundle['teacher_model'],'body':body})
        record={'identity':identity,'doc_id':doc['doc_id'],'source_key':doc['source_key'],'phase':args.phase,
            'condition':condition,'teacher_model':bundle['teacher_model'],'thinking_level':bundle['teacher_thinking_level'],'pdf_sha256':doc['pdf_sha256'],
            'counted_input_tokens':count,'request_completed':False,'maximum_reserved_usd':reserve,
            'reference_annotations_included':False,'label_provenance':'model_generated_teacher','semantic_correctness_verified':False}
        save(path,record)
        started=time.monotonic()
        print('START '+args.phase+' '+condition+' '+doc['doc_id'],flush=True)
        try:
            payload=post(bundle['teacher_model'],'generateContent',body)
            save(directory/'response.json',payload)
            candidate=(payload.get('candidates') or [{}])[0]
            text=''.join(p.get('text','') for p in candidate.get('content',{}).get('parts',[]) if not p.get('thought'))
            (directory/'response.txt').write_text(text)
            usage=payload.get('usageMetadata',{})
            input_tokens=usage.get('promptTokenCount',0)
            visible=usage.get('candidatesTokenCount',0)
            thinking=usage.get('thoughtsTokenCount',0)
            # Treat cached input at full price: conservative cost estimate.
            actual=(input_tokens*.75+(visible+thinking)*3.75)/1e6
            record.update(request_completed=True,served_model=payload.get('modelVersion'),usage=usage,
                input_tokens=input_tokens,visible_output_tokens=visible,thinking_tokens=thinking,
                stop_reason=candidate.get('finishReason'),estimated_usd_at_published_rates=actual)
            with mutex:
                ledger['entries'][identity].update(accounted_usd=actual,status='response_received')
                save(ledger_path,ledger)
            if candidate.get('finishReason')!='STOP':raise ValueError('Teacher did not finish normally')
            if condition=='line':
                spans,converted=validate_spans(text,doc['prepared'],bundle['labels'])
                save(directory/'spans.json',spans)
            else:
                converted,errors,valid=parse_response(text,bundle['labels'],len(doc['prepared']['pages']))
                if converted is None:raise ValueError('; '.join(errors))
            save(directory/'predictions.json',converted)
            record.update(structural_evidence_valid=True,annotation_count=len(converted['annotations']))
        except Exception as exc:
            record.update(error_type=type(exc).__name__,error=str(exc),structural_evidence_valid=False)
        record['latency_seconds']=round(time.monotonic()-started,3)
        save(path,record)
        print(json.dumps({k:record.get(k) for k in ['phase','condition','doc_id','structural_evidence_valid','annotation_count','latency_seconds','estimated_usd_at_published_rates','error_type']}),flush=True)
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        list(pool.map(call,tasks))


if __name__=='__main__':
    main()
