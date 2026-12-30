"""Uploads a finished data set to Cloudflare R2.

Files go to a new version folder first and the manifest is replaced last, so the app
never sees a half-finished update.
"""

import json
import os
from pathlib import Path

import boto3
from botocore.config import Config

from .package import MANIFEST

KEEP_VERSIONS = 3
CACHE_FOREVER = "public, max-age=31536000, immutable"
CACHE_BRIEFLY = "public, max-age=300"
CONTENT_TYPES = {
    ".geojson": "application/geo+json",
    ".gz": "application/gzip",
    ".json": "application/json",
    ".tar": "application/x-tar",
}


def client_from_environment():
    account_id = os.environ["R2_ACCOUNT_ID"]
    return boto3.client(
        "s3",
        endpoint_url=f"https://{account_id}.r2.cloudflarestorage.com",
        aws_access_key_id=os.environ["R2_ACCESS_KEY_ID"],
        aws_secret_access_key=os.environ["R2_SECRET_ACCESS_KEY"],
        region_name="auto",
        config=Config(
            request_checksum_calculation="when_required",
            response_checksum_validation="when_required",
        ),
    )


def publish(directory: Path, client, bucket: str) -> str:
    """Uploads the data set and returns the key of its manifest."""
    manifest = json.loads((directory / MANIFEST).read_text(encoding="utf-8"))
    prefix = f"{manifest['region']}/{manifest['dataset']}/"
    for file in manifest["files"]:
        _upload(client, bucket, directory / file["name"], prefix + file["path"], CACHE_FOREVER)
    manifest_key = prefix + MANIFEST
    _upload(client, bucket, directory / MANIFEST, manifest_key, CACHE_BRIEFLY)
    _delete_old_versions(client, bucket, prefix)
    return manifest_key


def _upload(client, bucket: str, path: Path, key: str, cache_control: str) -> None:
    content_type = CONTENT_TYPES.get(path.suffix, "application/octet-stream")
    client.upload_file(
        str(path),
        bucket,
        key,
        ExtraArgs={"CacheControl": cache_control, "ContentType": content_type},
    )


def _delete_old_versions(client, bucket: str, prefix: str) -> None:
    pages = client.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=prefix)
    keys_by_version: dict[str, list[str]] = {}
    for page in pages:
        for item in page.get("Contents", []):
            version, separator, _ = item["Key"].removeprefix(prefix).partition("/")
            if separator:
                keys_by_version.setdefault(version, []).append(item["Key"])
    for version in sorted(keys_by_version)[:-KEEP_VERSIONS]:
        for key in keys_by_version[version]:
            client.delete_object(Bucket=bucket, Key=key)
