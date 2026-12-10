"""Build a private source-only annotation packet for reserved review documents."""
import hashlib
import json
import shutil
from pathlib import Path
import fitz
from folklore_eval.predict import prompt_data

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'finetuning/local/independent-review-v1'


def main():
    if OUT.exists():
        raise FileExistsError('Preserve existing review packet')
    reserved = json.loads((ROOT/'finetuning/local/review-candidates-v1/manifest.json').read_text())
    dataset = json.loads((ROOT/'finetuning/local/distillation-expanded-v1/student_dataset.json').read_text())
    used = {item['document']['pdf_sha256'] for split in ['train','validation'] for item in dataset[split]}
    assert not used & {doc['pdf_sha256'] for doc in reserved['documents']}
    _, labels = prompt_data('regions','regions_v4')
    labels = [label for label in labels if label not in ['informant_explanation','collector_annotation']] + ['analysis']
    OUT.mkdir()
    (OUT/'pdfs').mkdir()
    documents = []
    for doc in reserved['documents']:
        pdf = ROOT/'finetuning/local/source-candidates'/doc['source_key']
        if hashlib.sha256(pdf.read_bytes()).hexdigest() != doc['pdf_sha256']:
            raise ValueError('Reserved source hash changed')
        shutil.copyfile(pdf,OUT/'pdfs'/(doc['doc_id']+'.pdf'))
        prepared = json.loads((ROOT/doc['prepared_source']).read_text())
        images = []
        with fitz.open(pdf) as source:
            for page_number, page in enumerate(source):
                image = f"{doc['doc_id']}-{page_number}.png"
                page.get_pixmap(matrix=fitz.Matrix(1.5,1.5)).save(OUT/image)
                images.append(image)
        documents.append({'doc_id':doc['doc_id'],'source_key':doc['source_key'],
                          'pdf_sha256':doc['pdf_sha256'],'component_id':doc['leakage_component_id'],'pdf_file':'pdfs/'+doc['doc_id']+'.pdf',
                          'pages':prepared['pages'],'images':images})
    payload = {'packet_version':1,'labels':labels,'documents':documents,
               'model_predictions_included':False,'annotation_status':'blank'}
    (OUT/'sources.json').write_text(json.dumps(payload,ensure_ascii=False,indent=2))
    template = (Path(__file__).parent/'review_template.html').read_text()
    (OUT/'index.html').write_text(template.replace('SOURCE_PAYLOAD',json.dumps(payload,ensure_ascii=False).replace('<','\\u003c')))
    (OUT/'blank_annotations.json').write_text(json.dumps({
        'packet_version':1,'reviewer':'','documents':[
            {'doc_id':doc['doc_id'],'pdf_sha256':doc['pdf_sha256'],'status':'unreviewed',
             'annotations':[],'uncertain_spans':[],'personal_mentions':[],
             'ocr_status':'unreviewed','notes':''} for doc in documents
        ]},indent=2))
    (OUT/'REVIEW_GUIDE.md').write_text(GUIDE)
    print(json.dumps({'documents':len(documents),'pages':sum(len(doc['pages']) for doc in documents),'labels':len(labels),'output':str(OUT)}))


GUIDE = '''# Working independent review guide

Open index.html in a browser. Enter your reviewer name or identifier. Review one
source page at a time using the scan and its OCR words. Click the first and last
word in a passage, choose a role, then add the annotation. A one-word passage uses
two clicks on that word. Every range stays on one page. Overlapping roles are
allowed when the source supports both. Use separate ranges for separated passages.

Save an export after each document and before closing the browser. Import the
latest export to resume. The packet starts blank. Exported JSON carries source
hashes and reviewer identity. Keep the packet and exports in private storage.

Read the complete source before assigning roles. Folklore item covers the actual
proverb, narrative, poem or other original expression. Translation covers a source-
provided rendering in another language. Preserve romanized originals as item text
when they express the original; classify literal/idiomatic glosses as translations.
Collection context covers who told it, how it was learned, where/when it is used,
and circumstances of telling or collection. Analysis covers interpretation,
symbolism and commentary, including both informant and collector perspectives.
Split ranges where function changes within a paragraph or across a page break.

Genre, origin and language require source evidence. Keep cultural/geographic
origin distinct from residence, informant background and collection location.
Use the corresponding person field for residence/background. Record ambiguous
normalization choices in notes with page and word IDs.

Informant fields describe the person supplying the folklore. Collector fields
describe the recorder. Inspect headers, footers and repeated mentions on every
page. A self-report may support both roles. Add an uncertain span when attribution
is ambiguous, and describe candidate roles in notes for adjudication. Leave an
unsupported field without an annotation; record source ambiguity explicitly.

Personal-mention flags are a separate review task. Flag names, addresses and other
personal details, including third-party mentions in the body. These flags form a
review inventory. An agreed masking policy and adjudication determine the final
masking evaluation scope.

Compare OCR against the scan. Mark usable, needs OCR review, or unusable. Record
problematic pages, word IDs and proposed corrections in notes. Canonical words
and IDs stay fixed throughout this review. Adjudicate OCR changes before freezing
an evaluation set so all models receive the same source representation.

After a full document review, mark reviewed. A second independent reviewer can
use a separate fresh packet or blank export. Reconcile differences afterward,
record unresolved cases, verify collector aliases against the training pool,
and freeze a source/annotation hash before model evaluation. The twelve sources
are reserved candidates until this qualification is complete.
'''

if __name__ == '__main__':
    main()
