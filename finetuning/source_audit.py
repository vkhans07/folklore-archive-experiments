"""Audit exact source coverage and inspect matching root scan manifests."""
import argparse
from collections import Counter
import json
from pathlib import Path
import xml.etree.ElementTree as ET
import boto3
from botocore.config import Config
from .pipeline import HERE, digest, load_records, write_json


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--export', type=Path, required=True)
    parser.add_argument('--inventory', type=Path, required=True)
    parser.add_argument('--endpoint', required=True)
    parser.add_argument('--profile', required=True)
    parser.add_argument('--region', required=True)
    parser.add_argument('--bucket', required=True)
    args = parser.parse_args()
    objects = json.loads(args.inventory.read_text())
    keys = {x['key'] for x in objects}
    records = load_records(args.export)
    expected = {r['filename'] for r in records}
    roots = sorted({k.split('/')[0] + '.pdf' for k in expected})
    client = boto3.Session(profile_name=args.profile, region_name=args.region).client('s3', endpoint_url=args.endpoint, config=Config(connect_timeout=10, read_timeout=30, retries={'total_max_attempts': 2, 'mode': 'standard'}))
    out = HERE / 'local/source-audit'
    out.mkdir(parents=True, exist_ok=True)
    manifest_objects = []
    for key in roots:
        if key not in keys:
            continue
        response = client.get_object(Bucket=args.bucket, Key=key)
        try:
            body = response['Body'].read()
        finally:
            response['Body'].close()
        entry = {'key': key, 'bytes': len(body), 'is_pdf_signature': body.startswith(b'%PDF-')}
        if body.lstrip().startswith(b'<Batch>'):
            xml = ET.fromstring(body)
            images = [e.text for e in xml.iter('Image')]
            entry.update(content_type_detected='xml_scan_batch', referenced_images=len(images), referenced_documents=len(list(xml.iter('Document'))), first_image=images[0] if images else None)
            path = out / (key + '.xml')
        else:
            entry['content_type_detected'] = 'pdf' if entry['is_pdf_signature'] else 'unknown'
            path = out / key
        path.write_bytes(body)
        entry['sha256'] = digest(path)
        manifest_objects.append(entry)
    matched = expected & keys
    report = {'bucket': args.bucket, 'endpoint': args.endpoint, 'inventory_sha256': digest(args.inventory),
        'object_count': len(objects), 'total_bytes': sum(o['size'] for o in objects), 'mongo_records': len(records),
        'unique_source_paths': len(expected), 'exact_source_matches': len(matched), 'missing_source_paths': len(expected - keys),
        'matches_by_folder': dict(Counter(k.split('/')[0] for k in matched)),
        'missing_by_folder': dict(Counter(k.split('/')[0] for k in expected - keys)),
        'matching_root_objects': manifest_objects,
        'note': 'A .pdf key or application/pdf content type does not establish that the bytes contain a PDF. No source-key aliases are inferred.'}
    write_json(out / 'coverage.json', report)
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
