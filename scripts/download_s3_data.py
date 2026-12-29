"""Download objects from S3-compatible object storage into the local data/ directory."""

import argparse
from pathlib import Path
from typing import Any

import boto3
from botocore.exceptions import BotoCoreError, ClientError

from ping_and_ring.config import settings
from ping_and_ring.constants import BAREONN_KB_DIR
from ping_and_ring.schema import SecretSettings
from ping_and_ring.utils.logger import get_logger

DEFAULT_BUCKET = settings.object_storage_defaults["bucket"]


# 1. S3 Downloader Service
class S3DataDownloader:
    """Downloads objects from an S3-compatible bucket into a local directory."""

    def __init__(self, secrets: SecretSettings | None = None) -> None:
        """Initialize the downloader with object storage credentials from SecretSettings.

        Args:
            secrets: Optional pre-loaded SecretSettings instance. Loaded from .env if omitted.

        Raises:
            ValueError: If any required S3 secret setting is missing.
        """
        self._secrets = secrets or SecretSettings()
        self._client = self._build_client()
        self.logger = get_logger(name="scripts.download_s3_data")

    def _build_client(self) -> Any:
        """Validate S3 credentials and construct a boto3 S3 client.

        Returns:
            Configured boto3 S3 client.

        Raises:
            ValueError: If endpoint, access key, secret key, or region is unset.
        """
        missing: list[str] = []
        if not self._secrets.aws_endpoint_url_s3:
            missing.append("AWS_ENDPOINT_URL_S3")
        if not self._secrets.aws_access_key_id:
            missing.append("AWS_ACCESS_KEY_ID")
        if not self._secrets.aws_secret_access_key:
            missing.append("AWS_SECRET_ACCESS_KEY")
        if not self._secrets.aws_region:
            missing.append("AWS_REGION")

        if missing:
            raise ValueError(f"Object storage configuration is incomplete; set {', '.join(missing)}.")

        return boto3.client(
            "s3",
            endpoint_url=self._secrets.aws_endpoint_url_s3,
            aws_access_key_id=self._secrets.aws_access_key_id.get_secret_value(),
            aws_secret_access_key=self._secrets.aws_secret_access_key.get_secret_value(),
            region_name=self._secrets.aws_region,
        )

    def list_keys(self, bucket: str, prefix: str = "") -> list[str]:
        """List all non-directory object keys in a bucket under an optional prefix.

        Args:
            bucket: Target S3 bucket name.
            prefix: Optional key prefix filter.

        Returns:
            List of object keys excluding directory placeholders.
        """
        paginator = self._client.get_paginator("list_objects_v2")
        page_kwargs: dict[str, str] = {"Bucket": bucket}
        if prefix:
            page_kwargs["Prefix"] = prefix

        keys: list[str] = []
        for page in paginator.paginate(**page_kwargs):
            for obj in page.get("Contents", []):
                key = obj.get("Key", "")
                if not key or key.endswith("/") or key.rsplit("/", 1)[-1] == ".emptyFolderPlaceholder":
                    continue
                keys.append(key)
        return keys

    def download_bucket(
        self,
        bucket: str = DEFAULT_BUCKET,
        dest_dir: Path = BAREONN_KB_DIR,
        prefix: str = "",
        overwrite: bool = False,
        dry_run: bool = False,
    ) -> dict[str, int]:
        """Download matching objects from the bucket into dest_dir, preserving key paths.

        Args:
            bucket: Source S3 bucket name.
            dest_dir: Local destination root directory.
            prefix: Optional S3 key prefix to filter objects.
            overwrite: Whether to overwrite existing local files.
            dry_run: If True, log planned downloads without writing files.

        Returns:
            Summary counts with keys 'downloaded', 'skipped', and 'total'.

        Raises:
            ValueError: If an S3 key resolves outside dest_dir.
            RuntimeError: If an S3 API or client error occurs.
        """
        resolved_dest = dest_dir.resolve()
        try:
            keys = self.list_keys(bucket=bucket, prefix=prefix)
        except (ClientError, BotoCoreError) as exc:
            raise RuntimeError(f"Failed to list objects in bucket '{bucket}': {exc}") from exc

        downloaded = 0
        skipped = 0

        for key in keys:
            target_path = self._resolve_target_path(resolved_dest, key)

            if target_path.exists() and not overwrite:
                self.logger.info("Skipping existing file: %s", target_path)
                skipped += 1
                continue

            if dry_run:
                self.logger.info("[DRY RUN] Would download s3://%s/%s -> %s", bucket, key, target_path)
                downloaded += 1
                continue

            target_path.parent.mkdir(parents=True, exist_ok=True)
            try:
                self._client.download_file(bucket, key, str(target_path))
            except (ClientError, BotoCoreError) as exc:
                raise RuntimeError(f"Failed to download 's3://{bucket}/{key}': {exc}") from exc

            self.logger.info("Downloaded s3://%s/%s -> %s", bucket, key, target_path)
            downloaded += 1

        return {"total": len(keys), "downloaded": downloaded, "skipped": skipped}

    @staticmethod
    def _resolve_target_path(resolved_dest: Path, key: str) -> Path:
        """Resolve an S3 key safely inside resolved_dest.

        Args:
            resolved_dest: Resolved destination root directory.
            key: S3 object key.

        Returns:
            Safe resolved local Path under resolved_dest.

        Raises:
            ValueError: If the key attempts path traversal outside resolved_dest.
        """
        relative_key = key.lstrip("/")
        target_path = (resolved_dest / relative_key).resolve()
        if not target_path.is_relative_to(resolved_dest):
            raise ValueError(f"Unsafe S3 key '{key}' resolves outside destination '{resolved_dest}'.")
        return target_path


# 2. CLI Entry Point
def _parse_args() -> argparse.Namespace:
    """Parse CLI arguments for the S3 download script."""
    parser = argparse.ArgumentParser(
        description="Download files from S3-compatible object storage into the local data/ directory."
    )
    parser.add_argument(
        "--bucket",
        type=str,
        default=DEFAULT_BUCKET,
        help=f"Source S3 bucket name (default: {DEFAULT_BUCKET}).",
    )
    parser.add_argument(
        "--prefix",
        type=str,
        default="",
        help="Optional S3 key prefix to filter objects.",
    )
    parser.add_argument(
        "--dest",
        type=Path,
        default=BAREONN_KB_DIR,
        help=f"Local destination directory (default: {BAREONN_KB_DIR}).",
    )
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="Overwrite existing local files instead of skipping them.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="List files that would be downloaded without writing to disk.",
    )
    return parser.parse_args()


def main() -> None:
    """Run the S3 data download CLI."""
    args = _parse_args()
    downloader = S3DataDownloader()
    stats = downloader.download_bucket(
        bucket=args.bucket,
        dest_dir=args.dest,
        prefix=args.prefix,
        overwrite=args.overwrite,
        dry_run=args.dry_run,
    )
    print(
        f"S3 sync complete for bucket '{args.bucket}': "
        f"total={stats['total']}, downloaded={stats['downloaded']}, skipped={stats['skipped']}"
    )


if __name__ == "__main__":
    main()
