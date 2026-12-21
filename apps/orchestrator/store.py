"""Object storage: artifacts, simulation documents and raw model output."""

from io import BytesIO
from urllib.parse import urlsplit

from app.settings import Settings
from minio import Minio
from minio.commonconfig import ENABLED, Filter
from minio.error import S3Error
from minio.lifecycleconfig import Expiration, LifecycleConfig, Rule

RAW_PREFIX = "raw/"
RAW_RETENTION_DAYS = 30


class ObjectStore:
    def __init__(self, settings: Settings) -> None:
        endpoint = urlsplit(settings.s3_endpoint)
        self.bucket = settings.s3_bucket
        self.client = Minio(
            endpoint.netloc,
            access_key=settings.s3_access_key.get_secret_value(),
            secret_key=settings.s3_secret_key.get_secret_value(),
            secure=endpoint.scheme == "https",
        )

    def prepare(self) -> None:
        """Create the bucket, and let raw model output expire (spec 9.1)."""
        if not self.client.bucket_exists(bucket_name=self.bucket):
            self.client.make_bucket(bucket_name=self.bucket)
        rule = Rule(
            ENABLED,
            rule_filter=Filter(prefix=RAW_PREFIX),
            rule_id="expire-raw-output",
            expiration=Expiration(days=RAW_RETENTION_DAYS),
        )
        self.client.set_bucket_lifecycle(bucket_name=self.bucket, config=LifecycleConfig([rule]))

    def put(self, key: str, data: bytes) -> str:
        self.client.put_object(
            bucket_name=self.bucket, object_name=key, data=BytesIO(data), length=len(data)
        )
        return f"s3://{self.bucket}/{key}"

    def get(self, key: str) -> bytes | None:
        try:
            response = self.client.get_object(bucket_name=self.bucket, object_name=key)
        except S3Error as error:
            if error.code == "NoSuchKey":
                return None
            raise
        try:
            return response.read()
        finally:
            response.close()
            response.release_conn()

    def read(self, uri: str) -> bytes | None:
        return self.get(uri.removeprefix(f"s3://{self.bucket}/"))
