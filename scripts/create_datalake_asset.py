#!/usr/bin/env python3
"""
Phase 2 helper — register the Biomni datalake (~11GB) as a Code Ocean data asset
so it is mounted, not re-downloaded, on every run.

IMPORTANT: The Code Ocean SDK creates data assets from S3 / GCS / a prior
computation — NOT from local files. There are two practical paths:

  A) From S3 (this script): you've already staged the datalake in a bucket.
       1. Download it once locally:
            python -c "from biomni.agent import A1; A1(path='./dl')"   # auto-downloads
       2. Upload ./dl/biomni_data to s3://<bucket>/<prefix>/biomni_data/...
       3. Run this script pointing at that bucket/prefix.

  B) Via a data-connector capsule (no S3 of your own): a tiny capsule whose run
     script curls Biomni's public release bucket into /results, then capture
     /results with scripts/run_capsule.py-style ComputationSource. Use this when
     you can't stage your own S3 bucket.

The mounted asset should expose either `biomni_data/data_lake/...` or
`data_lake/...` at its root — biomni_runtime.prepare_datalake() handles both.

Env:
    CODEOCEAN_DOMAIN, CODEOCEAN_TOKEN  (Data Asset r/w scope)
"""

from __future__ import annotations

import argparse
import os
import time

from codeocean import CodeOcean
from codeocean.data_asset import AWSS3Source, DataAssetParams, Source


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--bucket", required=True, help="S3 bucket holding the datalake")
    ap.add_argument("--prefix", default="biomni_data", help="Key prefix within the bucket")
    ap.add_argument("--name", default="Biomni Datalake v0.0.8")
    ap.add_argument("--keep-on-external", action="store_true",
                    help="Keep data in S3 instead of copying into Code Ocean storage")
    args = ap.parse_args()

    client = CodeOcean(domain=os.environ["CODEOCEAN_DOMAIN"], token=os.environ["CODEOCEAN_TOKEN"])

    print(f"Creating data asset from s3://{args.bucket}/{args.prefix} …")
    da = client.data_assets.create_data_asset(DataAssetParams(
        name=args.name,
        description=("Biomni biomedical knowledge base (~11GB): tool schemas, database "
                     "indexes, and reference data for the open-source Biomni A1 agent."),
        mount="biomni-datalake",
        tags=["biomni", "datalake", "reference-data"],
        source=Source(aws=AWSS3Source(
            bucket=args.bucket,
            prefix=args.prefix,
            keep_on_external_storage=args.keep_on_external,
            public=False,
        )),
    ))

    while True:
        d = client.data_assets.get_data_asset(da.id)
        if d.state == "ready":
            break
        if d.state == "failed":
            raise SystemExit(f"Data asset creation failed: {d.id}")
        print(f"  state={d.state} …")
        time.sleep(10)

    print(f"Datalake data asset ready: {da.id}")
    print("Attach it to the Biomni capsule with mount point 'biomni-datalake' "
          "(→ /data/biomni-datalake).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
