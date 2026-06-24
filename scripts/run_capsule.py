#!/usr/bin/env python3
"""
Phase 6 helper — trigger the Biomni capsule via the Code Ocean SDK, wait for it to
finish, capture /results as a governed data asset, and list the output files.

This is how Biomni becomes a step in a larger reproducible pipeline or an
automated batch job. Run it from anywhere with network access to Code Ocean.

Env:
    CODEOCEAN_DOMAIN   e.g. https://acmecorp-demo.codeocean.com
    CODEOCEAN_TOKEN    API token with Capsule (r/w) + Data Asset (r/w) scopes

Usage:
    python run_capsule.py \
        --capsule <capsule-uuid> \
        --datalake-asset <datalake-asset-uuid> \
        --input-asset <user-data-asset-uuid> \
        --prompt "Perform DESeq2 DE analysis on /data/user-input/counts.csv ..."
"""

from __future__ import annotations

import argparse
import os
import time

from codeocean import CodeOcean
from codeocean.computation import DataAssetsRunParam, RunParams
from codeocean.data_asset import ComputationSource, DataAssetParams, Source
from requests.adapters import HTTPAdapter
from urllib3.util import Retry


def make_client() -> CodeOcean:
    domain = os.environ["CODEOCEAN_DOMAIN"]
    client = CodeOcean(domain=domain, token=os.environ["CODEOCEAN_TOKEN"])
    retry = Retry(total=5, backoff_factor=1, backoff_jitter=0.5,
                  status_forcelist=[429, 500, 502, 503, 504])
    # Mount on scheme prefixes so retries apply regardless of how the domain is set.
    adapter = HTTPAdapter(max_retries=retry)
    client.session.mount("https://", adapter)
    client.session.mount("http://", adapter)
    return client


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--capsule", required=True, help="Biomni capsule UUID")
    ap.add_argument("--datalake-asset", required=True, help="Datalake data-asset UUID")
    ap.add_argument("--input-asset", help="User input data-asset UUID (optional)")
    ap.add_argument("--prompt", required=True, help="Natural-language analysis prompt")
    ap.add_argument("--name", default="Biomni Analysis", help="Result data-asset name")
    args = ap.parse_args()

    client = make_client()

    data_assets = [DataAssetsRunParam(id=args.datalake_asset, mount="biomni-datalake")]
    if args.input_asset:
        data_assets.append(DataAssetsRunParam(id=args.input_asset, mount="user-input"))

    # The capsule's run script reads BIOMNI_PROMPT; pass it as a named parameter.
    print("Starting computation…")
    comp = client.computations.run_capsule(RunParams(
        capsule_id=args.capsule,
        data_assets=data_assets,
        parameters=[args.prompt],  # surfaced to run as $1 / app parameter
    ))
    print(f"  computation id: {comp.id}")

    while True:
        c = client.computations.get_computation(comp.id)
        if c.state == "completed":
            print(f"  completed (exit_code={c.exit_code})")
            break
        if c.state == "failed":
            raise SystemExit(f"Computation failed: {c.id}")
        print(f"  state={c.state} …")
        time.sleep(30)

    print("Capturing /results as a data asset…")
    da = client.data_assets.create_data_asset(DataAssetParams(
        name=f"{args.name}",
        description=f"Biomni agent run. Prompt: {args.prompt[:120]}",
        mount="biomni-results",
        tags=["biomni", "automated-analysis"],
        source=Source(computation=ComputationSource(id=comp.id)),
    ))
    while True:
        d = client.data_assets.get_data_asset(da.id)
        if d.state == "ready":
            break
        if d.state == "failed":
            raise SystemExit(f"Data asset creation failed: {d.id}")
        time.sleep(10)
    print(f"  result data asset: {da.id}")

    print("Result files:")
    for item in client.computations.list_computation_results(comp.id).items:
        print(f"  {item.type:5}  {item.path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
