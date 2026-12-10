# Where the archive scans are stored

On December 9 the folklorearchive bucket listed 3,671 objects. The inventory covered every listed key. The 214 item PDFs matched the local audit by key and byte size. The earlier audit opened all 214. The new listing did not rehash their full contents.

| Objects | Count | Evidence |
|---|---:|---|
| Folder-level item PDFs | 214 | Three collection folders, 560 pages in the cached source audit |
| Root keys ending in .pdf | 3,451 | A range read of the first 1,024 bytes of every object found a Batch XML header |
| Root keys ending in .xml | 3 | All three parsed as scan-batch manifests |
| Folder markers | 3 | Zero-byte keys ending in a slash |
| Total | 3,671 | All listed objects accounted for |

The Philippines folkspeech manifest contains 73 document entries and 95 image references. The Philippines games manifest contains 101 entries and 213 image references. Folklore Collections contains two entries and 34 image references. Across those three files, zero of the 342 referenced image paths matched a listed key after converting backslashes to slashes. Manifest entries provide a route for asking the archive custodian for scans. They do not supply page pixels or transcription for a source-grounded evaluation.

Of the 214 item PDFs, 140 were used for expanded training, 35 for generated-label validation and six for the subsequent mode challenge. The remaining 33 include 12 independent-review reservations, ten additional length-excluded PDFs, eight source-quality exclusions, two benchmark-overlap or large-bundle-component exclusions, and one collector-overlap quarantine. A 182-page physical PDF contains multiple items and duplicated material, so treating each page as a new independent document would distort the evaluation.

The private request manifest lists 100 missing PDF paths sampled across 11 database folders. Acquiring the underlying scans and checking content overlap are prerequisites for testing this frozen adapter on 100 additional documents. The request manifest and source inventories remain in the ignored local data directory.

[Source audit](corpus_audit_2026_12_04.md) · [Six-document challenge](mode_suite_2026_12_09.md)
