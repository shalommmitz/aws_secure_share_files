#!/usr/bin/env python3
from __future__ import annotations

import argparse
import sys
from datetime import datetime, timezone
from typing import Any, Iterable

from file_index import build_tree, render_index_html, summarize_tree


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Generate a static index.html file browser from S3 objects and upload it to the bucket."
    )
    parser.add_argument(
        "--cloudfront-domain",
        help="Optional CloudFront domain for absolute file links, for example d111111abcdef8.cloudfront.net.",
    )
    parser.add_argument(
        "--distribution-id",
        help="CloudFront distribution ID to invalidate after uploading index.html.",
    )
    parser.add_argument(
        "--invalidate",
        action="store_true",
        help="Create a CloudFront invalidation for /index.html and / after upload. Requires --distribution-id.",
    )
    return parser.parse_args()


def iter_bucket_objects(s3_client: Any, bucket_name: str) -> Iterable[dict[str, Any]]:
    paginator = s3_client.get_paginator("list_objects_v2")
    for page in paginator.paginate(Bucket=bucket_name):
        yield from page.get("Contents", [])


def upload_index_html(s3_client: Any, bucket_name: str, html_body: str) -> None:
    s3_client.put_object(
        Bucket=bucket_name,
        Key="index.html",
        Body=html_body.encode("utf-8"),
        ContentType="text/html; charset=utf-8",
        CacheControl="no-cache",
    )


def create_invalidation(cloudfront_client: Any, distribution_id: str) -> str:
    caller_reference = datetime.now(timezone.utc).strftime("index-html-%Y%m%dT%H%M%S%fZ")
    response = cloudfront_client.create_invalidation(
        DistributionId=distribution_id,
        InvalidationBatch={
            "CallerReference": caller_reference,
            "Paths": {
                "Quantity": 2,
                "Items": ["/index.html", "/"],
            },
        },
    )
    return response["Invalidation"]["Id"]


def main() -> None:
    from portal_config import ConfigError, load_portal_config

    args = parse_args()

    if args.invalidate and not args.distribution_id:
        print(
            "Argument error: --invalidate requires --distribution-id.",
            file=sys.stderr,
        )
        raise SystemExit(2)

    try:
        config = load_portal_config()
    except ConfigError as exc:
        print(f"Configuration error: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc

    import boto3

    s3_client = boto3.client("s3", region_name=config.region)
    root, file_count = build_tree(iter_bucket_objects(s3_client, config.bucket_name))

    html_body = render_index_html(
        root,
        file_count=file_count,
        bucket_name=config.bucket_name,
        cloudfront_domain=args.cloudfront_domain,
    )
    upload_index_html(s3_client, config.bucket_name, html_body)

    print(
        f"Uploaded index.html to s3://{config.bucket_name}/index.html; "
        f"{summarize_tree(root, file_count)}"
    )

    if args.invalidate:
        cloudfront_client = boto3.client("cloudfront", region_name=config.region)
        invalidation_id = create_invalidation(cloudfront_client, args.distribution_id)
        print(
            f"Created CloudFront invalidation {invalidation_id} "
            f"for distribution {args.distribution_id}."
        )


if __name__ == "__main__":
    main()
