#!/usr/bin/env python3
"""Upload a WACZ archive to Cloudflare R2 using its S3-compatible API."""
import os
import pathlib
import sys
import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError


def required(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise ValueError(f"Missing required environment variable: {name}")
    return value


def main() -> int:
    if len(sys.argv) != 2:
        print("Usage: upload_to_r2.py path/to/archive.wacz", file=sys.stderr)
        return 2

    archive = pathlib.Path(sys.argv[1])
    if not archive.is_file() or archive.stat().st_size <= 0:
        print("WACZ file is missing or empty", file=sys.stderr)
        return 3
    if not archive.name.startswith("taniecerotycznygdansk-") or archive.suffix.lower() != ".wacz":
        print("Unexpected archive filename", file=sys.stderr)
        return 4

    try:
        account_id = required("CLOUDFLARE_ACCOUNT_ID")
        access_key = required("R2_ACCESS_KEY_ID")
        secret_key = required("R2_SECRET_ACCESS_KEY")
        bucket = required("R2_BUCKET_NAME")
        public_base = required("R2_PUBLIC_BASE_URL").rstrip("/")

        endpoint = f"https://{account_id}.r2.cloudflarestorage.com"
        client = boto3.client(
            "s3",
            endpoint_url=endpoint,
            region_name="auto",
            aws_access_key_id=access_key,
            aws_secret_access_key=secret_key,
            config=Config(signature_version="s3v4", retries={"max_attempts": 3}),
        )

        key = archive.name
        client.upload_file(
            str(archive),
            bucket,
            key,
            ExtraArgs={
                "ContentType": "application/wacz",
                "CacheControl": "public, max-age=31536000, immutable",
                "Metadata": {"archive-date": key.removeprefix("taniecerotycznygdansk-").removesuffix(".wacz")},
            },
        )

        head = client.head_object(Bucket=bucket, Key=key)
        if int(head.get("ContentLength", -1)) != archive.stat().st_size:
            raise RuntimeError("R2 verification failed: uploaded object size differs from local WACZ size")

        url = f"{public_base}/{key}"
        print(f"R2_UPLOAD_OK name={key} bytes={head['ContentLength']} url={url}")
        return 0
    except (ValueError, BotoCoreError, ClientError, RuntimeError) as exc:
        print(f"R2 upload failed: {exc}", file=sys.stderr)
        return 5


if __name__ == "__main__":
    raise SystemExit(main())
