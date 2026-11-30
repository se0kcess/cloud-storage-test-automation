"""S3 general purpose bucket용 최소 adapter. SDK 응답/ClientError를 보존한다."""

import os
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

import boto3
from botocore.config import Config

ROOT = Path(__file__).resolve().parents[1]


@dataclass(frozen=True)
class S3Settings:
    target: str = "local"
    region: str = "ap-northeast-2"
    endpoint_url: str | None = None
    access_key: str | None = field(default=None, repr=False)
    secret_key: str | None = field(default=None, repr=False)

    def __post_init__(self):
        if self.target not in {"local", "ec2", "aws"}:
            raise ValueError("target은 local, ec2, aws 중 하나여야 합니다.")
        if not self.region:
            raise ValueError("리전이 필요합니다.")
        if self.target == "aws":
            if self.endpoint_url or self.access_key or self.secret_key:
                raise ValueError("AWS 대상은 endpoint/키 직접 지정 대신 SDK 기본 인증 체인을 사용합니다.")
            return
        endpoint = urlsplit(self.endpoint_url or "")
        if (endpoint.scheme not in {"http", "https"}
                or endpoint.hostname not in {"127.0.0.1", "localhost", "::1"}
                or endpoint.username is not None or endpoint.password is not None
                or endpoint.path not in {"", "/"} or endpoint.query or endpoint.fragment):
            raise ValueError("MinIO 대상은 loopback endpoint만 허용합니다. EC2는 SSM 터널을 사용하세요.")
        if not self.access_key or not self.secret_key:
            raise ValueError("MinIO 전용 자격증명이 필요합니다. AWS 키로 대체하지 않습니다.")

    @classmethod
    def from_env(cls, target="local", env_file=ROOT / ".env"):
        # AWS 분기는 .env와 MINIO_ROOT_*를 읽거나 boto3 전역 환경을 변경하지 않는다.
        if target == "aws":
            return cls(target="aws", region=os.getenv("AWS_DEFAULT_REGION")
                       or os.getenv("AWS_REGION") or "ap-northeast-2")
        values = {}
        if Path(env_file).exists():
            for line in Path(env_file).read_text().splitlines():
                if line.strip() and not line.lstrip().startswith("#"):
                    key, value = line.split("=", 1)
                    values[key.strip()] = value.strip()

        def value(key, default=None):
            return os.environ.get(key, values.get(key, default))

        if target == "ec2":
            # EC2 지정 시 로컬 endpoint/계정으로 조용히 대체하지 않는다.
            return cls(target=target, region=value("AWS_DEFAULT_REGION", "ap-northeast-2"),
                       endpoint_url=value("EC2_S3_ENDPOINT_URL"),
                       access_key=value("EC2_MINIO_ACCESS_KEY"),
                       secret_key=value("EC2_MINIO_SECRET_KEY"))
        return cls(target=target, region=value("AWS_DEFAULT_REGION", "ap-northeast-2"),
                   endpoint_url=value("S3_ENDPOINT_URL", "http://127.0.0.1:9000"),
                   access_key=value("MINIO_ROOT_USER"), secret_key=value("MINIO_ROOT_PASSWORD"))


class S3Client:
    def __init__(self, settings: S3Settings, session=None):
        self.settings = settings
        session = session if session is not None else boto3.Session()
        kwargs = {"region_name": settings.region, "config": Config(
            signature_version="s3v4", connect_timeout=3, read_timeout=10,
            retries={"mode": "standard", "total_max_attempts": 1},
            ignore_configured_endpoint_urls=True,
            s3={"addressing_style": "auto" if settings.target == "aws" else "path"},
        )}
        if settings.target != "aws":
            kwargs.update(endpoint_url=settings.endpoint_url,
                          aws_access_key_id=settings.access_key,
                          aws_secret_access_key=settings.secret_key)
        self.sdk = session.client("s3", **kwargs)

    def create_bucket(self, bucket):
        params = {"Bucket": bucket}
        if self.settings.target == "aws" and self.settings.region != "us-east-1":
            params["CreateBucketConfiguration"] = {"LocationConstraint": self.settings.region}
        return self.sdk.create_bucket(**params)

    def head_bucket(self, bucket):
        return self.sdk.head_bucket(Bucket=bucket)

    def delete_bucket(self, bucket):
        # 재귀 삭제하지 않는다. 비어 있지 않은 bucket의 오류도 호출자에게 전달한다.
        return self.sdk.delete_bucket(Bucket=bucket)

    def put_object(self, bucket, key, data):
        return self.sdk.put_object(Bucket=bucket, Key=key, Body=data)

    def head_object(self, bucket, key):
        return self.sdk.head_object(Bucket=bucket, Key=key)

    def get_bytes(self, bucket, key):
        response = self.sdk.get_object(Bucket=bucket, Key=key)
        with response["Body"] as body:
            return body.read()

    def list_keys(self, bucket):
        # 한 번의 list_objects_v2 응답이 전체 목록이 아닐 수 있어 paginator를 사용한다.
        pages = self.sdk.get_paginator("list_objects_v2").paginate(Bucket=bucket)
        return [item["Key"] for page in pages for item in page.get("Contents", [])]

    def delete_object(self, bucket, key):
        return self.sdk.delete_object(Bucket=bucket, Key=key)

    def close(self):
        self.sdk.close()
