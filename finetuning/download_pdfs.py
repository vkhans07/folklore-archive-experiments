"""Read-only S3/Wasabi retrieval. Uses the existing boto3 credential chain.

Requires --bucket and --endpoint-url explicitly: the legacy bucket name in the
backend is folklorearchive, but the current Wasabi bucket/region is unconfirmed.
Never creates buckets, users, credentials or access-list entries.
"""
import argparse
import json
from pathlib import Path

from .pipeline import HERE, digest, load_records, write_json


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--export", type=Path, required=True)
    parser.add_argument("--bucket", required=True)
    parser.add_argument("--endpoint-url", required=True)
    parser.add_argument("--region", required=True)
    parser.add_argument("--profile")
    parser.add_argument("--out", type=Path, default=HERE / "local/pdfs")
    parser.add_argument("--filename", help="Retrieve one exact source key first")
    parser.add_argument("--limit", type=int, default=1, help="Default smoke check: one PDF. Set 496 for this export.")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--inventory", type=Path, help="Download exact keys in a saved inventory")
    args = parser.parse_args()
    if not args.endpoint_url.startswith("https://"):
        parser.error("Endpoint must use HTTPS")
    if args.limit < 1:
        parser.error("Limit must be positive")
    rows = load_records(args.export)
    keys = sorted({r["filename"] for r in rows})
    if args.filename:
        if args.filename not in keys:
            parser.error("Filename does not occur in the export")
        keys = [args.filename]
    missing_keys = []
    if args.inventory:
        available = {entry["key"] for entry in json.loads(args.inventory.read_text())}
        missing_keys = sorted(set(keys) - available)
        keys = [key for key in keys if key in available]
    keys = keys[:args.limit]
    if args.dry_run:
        print(json.dumps({"bucket": args.bucket, "endpoint": args.endpoint_url, "keys": keys}))
        return
    import boto3
    import fitz
    client = boto3.Session(profile_name=args.profile, region_name=args.region).client("s3", endpoint_url=args.endpoint_url)
    manifest_path = args.out / "download_manifest.json"
    previous = {}
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text())
        if (manifest["bucket"], manifest["endpoint"], manifest["source_export_sha256"]) != (
                args.bucket, args.endpoint_url, digest(args.export)):
            raise ValueError("Cached download provenance differs; use a fresh output directory")
        previous = {entry["filename"]: entry for entry in manifest["files"]}
    results = []
    for key in keys:
        path = args.out / key
        if path.exists():
            with fitz.open(path) as pdf:
                if not pdf.is_pdf or not pdf.page_count:
                    raise ValueError("Cached source is not a valid PDF")
            results.append({"filename": key, "status": "cached", "sha256": digest(path)})
            previous[key] = {**previous.get(key, {}), **results[-1]}
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        partial = path.with_suffix(".pdf.part")
        # get_object only; no list/write permission required on the bucket.
        response = client.get_object(Bucket=args.bucket, Key=key)
        try:
            with partial.open("wb") as output:
                for chunk in response["Body"].iter_chunks(chunk_size=1024 * 1024):
                    output.write(chunk)
        finally:
            response["Body"].close()
        with fitz.open(stream=partial.read_bytes(), filetype="pdf") as pdf:
            if not pdf.page_count:
                raise ValueError("Downloaded PDF is empty")
            page_count = pdf.page_count
        partial.replace(path)
        results.append({"filename": key, "status": "downloaded", "pages": page_count,
                        "sha256": digest(path), "etag": response.get("ETag")})
        previous[key] = results[-1]
        write_json(manifest_path, {"bucket": args.bucket, "endpoint": args.endpoint_url,
                   "source_export_sha256": digest(args.export), "files": list(previous.values())})
    write_json(manifest_path, {"bucket": args.bucket, "endpoint": args.endpoint_url,
               "source_export_sha256": digest(args.export), "files": list(previous.values())})
    if args.inventory:
        write_json(args.out / "missing_source_keys.json", {"missing_keys": missing_keys, "inventory_sha256": digest(args.inventory)})
    print(json.dumps({"pdfs": len(results), "missing_keys": len(missing_keys), "out": str(args.out)}))


if __name__ == "__main__":
    main()
