import json
from pathlib import Path

import boto3
import pytest
from moto import mock_aws

from mountain_buddy_data.config import load_config
from mountain_buddy_data.package import write_manifest
from mountain_buddy_data.publish import publish

BUCKET = "test"
CONFIG = Path(__file__).parents[1] / "config" / "pilot.toml"


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "test")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "test")
    with mock_aws():
        client = boto3.client("s3", region_name="us-east-1")
        client.create_bucket(Bucket=BUCKET)
        yield client


@pytest.fixture
def data_set(tmp_path):
    (tmp_path / "map.pmtiles").write_bytes(b"tiles")
    write_manifest(tmp_path, load_config(CONFIG), "map", [], {})
    return tmp_path


def keys(client) -> list[str]:
    return [item["Key"] for item in client.list_objects_v2(Bucket=BUCKET)["Contents"]]


def test_manifest_points_to_the_uploaded_file(client, data_set):
    manifest_key = publish(data_set, client, BUCKET)

    body = client.get_object(Bucket=BUCKET, Key=manifest_key)["Body"].read()
    [file] = json.loads(body)["files"]
    uploaded = client.get_object(Bucket=BUCKET, Key="pilot/map/" + file["path"])
    assert uploaded["Body"].read() == b"tiles"
    assert "immutable" in uploaded["CacheControl"]


def test_only_old_versions_of_the_same_data_set_are_deleted(client, data_set):
    for version in ("20260101T000000Z", "20260108T000000Z", "20260115T000000Z"):
        client.put_object(Bucket=BUCKET, Key=f"pilot/map/{version}/map.pmtiles", Body=b"")
    client.put_object(Bucket=BUCKET, Key="pilot/terrain/20250101T000000Z/a", Body=b"")

    publish(data_set, client, BUCKET)

    remaining = keys(client)
    assert not any("20260101T000000Z" in key for key in remaining)
    assert "pilot/map/20260108T000000Z/map.pmtiles" in remaining
    assert "pilot/terrain/20250101T000000Z/a" in remaining
