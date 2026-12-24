"""Storage abstraction layer with MinIO and local filesystem implementations."""

import os
from functools import lru_cache
from pathlib import Path
from typing import Protocol

from minio import Minio
from minio.error import S3Error

from backend.core.config import settings


class StorageProtocol(Protocol):
    """Protocol defining storage interface."""

    def upload_file(self, key: str, data: bytes, content_type: str) -> None:
        """
        Upload file to storage.

        Args:
            key: Storage key/path for the file
            data: File content as bytes
            content_type: MIME type of the file
        """
        ...

    def download_file(self, key: str) -> bytes:
        """
        Download file from storage.

        Args:
            key: Storage key/path for the file

        Returns:
            File content as bytes
        """
        ...

    def delete_file(self, key: str) -> None:
        """Delete a file. Deleting a missing file is not an error."""
        ...

    def ping(self) -> None:
        """Raise if the storage is unreachable."""
        ...


class MinIOStorageClient:
    """MinIO/S3-compatible storage client."""

    def __init__(self) -> None:
        """Initialize MinIO client from settings."""
        # Internal client for uploads/downloads (uses Docker internal hostname)
        self.client = Minio(
            settings.MINIO_ENDPOINT,
            access_key=settings.MINIO_ACCESS_KEY,
            secret_key=settings.MINIO_SECRET_KEY,
            secure=settings.MINIO_SECURE,
        )
        self.bucket = settings.MINIO_BUCKET
        self._ensure_bucket_exists()

    def _ensure_bucket_exists(self) -> None:
        """Create bucket if it doesn't exist."""
        try:
            if not self.client.bucket_exists(self.bucket):
                self.client.make_bucket(self.bucket)
        except S3Error as e:
            if e.code == "BucketAlreadyOwnedByYou":
                pass  # bucket already exists, that's fine
            else:
                raise RuntimeError(f"Failed to ensure bucket exists: {e}") from e

    def upload_file(self, key: str, data: bytes, content_type: str) -> None:
        """Upload file to MinIO."""
        from io import BytesIO

        try:
            self.client.put_object(
                self.bucket,
                key,
                BytesIO(data),
                length=len(data),
                content_type=content_type,
            )
        except S3Error as e:
            raise RuntimeError(f"Failed to upload file to MinIO: {e}") from e

    def download_file(self, key: str) -> bytes:
        """Download file from MinIO."""
        try:
            response = self.client.get_object(self.bucket, key)
            data = response.read()
            response.close()
            response.release_conn()
            return data
        except S3Error as e:
            raise RuntimeError(f"Failed to download file from MinIO: {e}") from e

    def delete_file(self, key: str) -> None:
        """Delete file from MinIO."""
        try:
            self.client.remove_object(self.bucket, key)
        except S3Error as e:
            raise RuntimeError(f"Failed to delete file from MinIO: {e}") from e

    def ping(self) -> None:
        """Raise if MinIO is unreachable."""
        self.client.bucket_exists(self.bucket)


class LocalStorageClient:
    """Local filesystem storage client."""

    def __init__(self) -> None:
        """Initialize local storage client from settings."""
        self.storage_path = Path(settings.LOCAL_STORAGE_PATH)
        self.storage_path.mkdir(parents=True, exist_ok=True)

    def upload_file(self, key: str, data: bytes, content_type: str) -> None:
        """Upload file to local filesystem."""
        file_path = self.storage_path / key
        file_path.parent.mkdir(parents=True, exist_ok=True)

        try:
            with open(file_path, "wb") as f:
                f.write(data)
        except OSError as e:
            raise RuntimeError(f"Failed to write file to local storage: {e}") from e

    def download_file(self, key: str) -> bytes:
        """Download file from local filesystem."""
        file_path = self.storage_path / key

        try:
            with open(file_path, "rb") as f:
                return f.read()
        except OSError as e:
            raise RuntimeError(f"Failed to read file from local storage: {e}") from e

    def delete_file(self, key: str) -> None:
        """Delete file from local filesystem."""
        (self.storage_path / key).unlink(missing_ok=True)

    def ping(self) -> None:
        """Raise if the storage directory is not writable."""
        if not os.access(self.storage_path, os.W_OK):
            raise RuntimeError("Storage directory is not writable")


@lru_cache(maxsize=1)
def get_storage_client() -> StorageProtocol:
    """
    Factory function to get storage client based on configuration.

    Returns:
        Storage client instance (MinIO or Local)
    """
    if settings.STORAGE_BACKEND == "minio":
        return MinIOStorageClient()
    elif settings.STORAGE_BACKEND == "local":
        return LocalStorageClient()
    else:
        raise ValueError(
            f"Invalid STORAGE_BACKEND: {settings.STORAGE_BACKEND}. "
            "Must be 'minio' or 'local'."
        )
