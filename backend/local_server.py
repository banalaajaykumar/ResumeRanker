"""
Local HTTP adapter for running the ResumeRanker AWS Lambda handlers locally.

Runs in offline local mode by default (in-memory DynamoDB, S3, and CloudWatch
fakes matching tests/test_backend.py) so you can test the full React + Python
workflow without an AWS account or modifying backend/app.py or template.yaml.

Usage:
    source backend/venv/bin/activate
    python backend/local_server.py

Optional environment variables:
    LOCAL_HOST=127.0.0.1
    LOCAL_PORT=8000
    JWT_SECRET=local-dev-secret-at-least-16-chars
    USE_LOCAL_AWS_MOCKS=1   # Set to 0 to use real AWS boto3 resources
"""

from __future__ import annotations

import io
import json
import logging
import os
import sys
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

from botocore.exceptions import ClientError

# Ensure backend/app.py is importable regardless of current working directory
BACKEND_DIR = os.path.dirname(os.path.abspath(__file__))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

# Set safe local defaults before importing or invoking handlers
os.environ.setdefault("USERS_TABLE", "local-users")
os.environ.setdefault("RESUMES_TABLE", "local-resumes")
os.environ.setdefault("RESUMES_BUCKET", "local-resumes-bucket")
os.environ.setdefault("JWT_SECRET", "local-dev-secret-at-least-16-chars")
os.environ.setdefault("ALLOWED_ORIGIN", "*")

import app  # noqa: E402

logger = logging.getLogger("ResumeRankerLocal")
logging.basicConfig(level=logging.INFO, format="[%(asctime)s] %(levelname)s %(message)s")


# ---------------------------------------------------------------------------
# Thread-safe in-memory AWS mocks (reusing tests/test_backend.py pattern)
# ---------------------------------------------------------------------------
class LocalUsersTable:
    def __init__(self, lock: threading.Lock):
        self._lock = lock
        self.items: dict[str, dict[str, Any]] = {}

    def put_item(self, Item: dict[str, Any], ConditionExpression: str | None = None) -> None:
        email = Item["email"]
        with self._lock:
            if ConditionExpression and email in self.items:
                raise ClientError(
                    {"Error": {"Code": "ConditionalCheckFailedException", "Message": "Exists"}},
                    "PutItem",
                )
            self.items[email] = dict(Item)

    def get_item(self, Key: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            item = self.items.get(Key["email"])
            return {"Item": dict(item)} if item else {}


class LocalResumesTable:
    def __init__(self, lock: threading.Lock):
        self._lock = lock
        self.items: dict[tuple[str, str], dict[str, Any]] = {}

    def put_item(
        self, Item: dict[str, Any], ConditionExpression: str | None = None
    ) -> None:
        key = (Item["user_id"], Item["resume_id"])
        with self._lock:
            if ConditionExpression and key in self.items:
                raise ClientError(
                    {"Error": {"Code": "ConditionalCheckFailedException", "Message": "Exists"}},
                    "PutItem",
                )
            self.items[key] = dict(Item)

    def get_item(self, Key: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            item = self.items.get((Key["user_id"], Key["resume_id"]))
            return {"Item": dict(item)} if item else {}

    def query(self, **kwargs: Any) -> dict[str, Any]:
        cond = kwargs.get("KeyConditionExpression")
        user_id = None
        if hasattr(cond, "_values") and len(cond._values) >= 2:
            user_id = cond._values[1]
        with self._lock:
            matched = [dict(v) for (uid, _rid), v in self.items.items() if uid == user_id]
        start_key = kwargs.get("ExclusiveStartKey")
        if start_key:
            matched = [m for m in matched if m["resume_id"] > start_key.get("resume_id", "")]
        return {"Items": matched}

    def delete_item(self, Key: dict[str, Any]) -> None:
        with self._lock:
            self.items.pop((Key["user_id"], Key["resume_id"]), None)


class LocalDynamoResource:
    def __init__(self):
        self._lock = threading.Lock()
        self._users = LocalUsersTable(self._lock)
        self._resumes = LocalResumesTable(self._lock)
        self.tables: dict[str, Any] = {
            os.environ["USERS_TABLE"]: self._users,
            os.environ["RESUMES_TABLE"]: self._resumes,
        }

    def Table(self, name: str) -> Any:
        if name in self.tables:
            return self.tables[name]
        if "users" in name.lower():
            return self._users
        return self._resumes


class LocalS3Client:
    def __init__(self, base_url: str):
        self._lock = threading.Lock()
        self.base_url = base_url.rstrip("/")
        self.objects: dict[tuple[str, str], bytes] = {}

    def generate_presigned_url(
        self, ClientMethod: str, Params: dict[str, Any], ExpiresIn: int
    ) -> str:
        bucket = urllib.parse.quote(str(Params["Bucket"]), safe="")
        key = urllib.parse.quote(str(Params["Key"]), safe="/")
        url = f"{self.base_url}/_local_s3/{key}?bucket={bucket}&expires={ExpiresIn}"
        if "ContentLength" in Params:
            url += f"&contentLength={int(Params['ContentLength'])}"
        return url

    def put_object_bytes(self, bucket: str, key: str, data: bytes) -> None:
        with self._lock:
            self.objects[(bucket, key)] = data

    def get_object(self, Bucket: str, Key: str) -> dict[str, Any]:
        with self._lock:
            data = self.objects.get((Bucket, Key))
        if data is None:
            raise ClientError(
                {"Error": {"Code": "NoSuchKey", "Message": "Not found"}},
                "GetObject",
            )
        return {"ContentLength": len(data), "Body": io.BytesIO(data)}

    def delete_object(self, Bucket: str, Key: str) -> None:
        with self._lock:
            self.objects.pop((Bucket, Key), None)


class LocalCloudWatchClient:
    def __init__(self):
        self.metrics: list[tuple[str, list[dict[str, Any]]]] = []

    def put_metric_data(self, Namespace: str, MetricData: list[dict[str, Any]]) -> None:
        self.metrics.append((Namespace, MetricData))


# ---------------------------------------------------------------------------
# HTTP <-> API Gateway Lambda Adapter
# ---------------------------------------------------------------------------
def _cors_headers() -> dict[str, str]:
    origin = os.environ.get("ALLOWED_ORIGIN", "*").strip() or "*"
    return {
        "Access-Control-Allow-Origin": origin,
        "Access-Control-Allow-Headers": "Content-Type,Authorization",
        "Access-Control-Allow-Methods": "GET,POST,PUT,DELETE,OPTIONS",
    }


def make_handler_class(local_s3: LocalS3Client | None):
    class LambdaHttpRequestHandler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, format: str, *args: Any) -> None:
            logger.info("%s - %s", self.address_string(), format % args)

        def _send_response_dict(self, status_code: int, headers: dict[str, str], body_bytes: bytes) -> None:
            self.send_response(status_code)
            merged_headers = {**_cors_headers(), **headers}
            for k, v in merged_headers.items():
                if k.lower() in {"content-length", "transfer-encoding", "connection"}:
                    continue
                self.send_header(k, str(v))
            self.send_header("Content-Length", str(len(body_bytes)))
            self.end_headers()
            if body_bytes:
                self.wfile.write(body_bytes)

        def _send_json(self, status_code: int, payload: dict[str, Any]) -> None:
            raw = json.dumps(payload).encode("utf-8")
            self._send_response_dict(status_code, {"Content-Type": "application/json"}, raw)

        def _read_body(self) -> tuple[bytes | None, str | None]:
            raw_len = self.headers.get("Content-Length")
            if not raw_len:
                return b"", None
            try:
                length = int(raw_len)
            except ValueError:
                return None, "Invalid Content-Length header."
            if length < 0:
                return None, "Negative Content-Length header."
            if length > app.MAX_RESUME_BYTES:
                return None, f"Payload exceeds {app.MAX_RESUME_BYTES} byte limit."
            return self.rfile.read(length), None

        def _dispatch(self, method: str) -> None:
            if method == "OPTIONS":
                self._send_response_dict(200, {"Content-Type": "application/json"}, b'{"ok":true}')
                return

            parsed = urllib.parse.urlsplit(self.path)
            path = urllib.parse.unquote(parsed.path)
            raw_qs = urllib.parse.parse_qs(parsed.query, keep_blank_values=True)
            query_params = {k: v[-1] for k, v in raw_qs.items()}

            raw_body, err_msg = self._read_body()
            if err_msg is not None or raw_body is None:
                self._send_json(400, {"error": err_msg or "Invalid request body."})
                return

            # Handle direct browser PUT upload to local S3 pre-signed URL
            if method == "PUT" and path.startswith("/_local_s3/"):
                if local_s3 is None:
                    self._send_json(404, {"error": "Local S3 endpoint is disabled in AWS mode."})
                    return
                s3_key = path[len("/_local_s3/") :]
                bucket = query_params.get("bucket") or os.environ["RESUMES_BUCKET"]
                if not s3_key:
                    self._send_json(400, {"error": "Missing S3 key."})
                    return
                expected_len = query_params.get("contentLength")
                if expected_len is not None:
                    try:
                        if len(raw_body) != int(expected_len):
                            self._send_json(403, {"error": "Uploaded file size does not match pre-signed ContentLength."})
                            return
                    except ValueError:
                        self._send_json(400, {"error": "Invalid signed contentLength parameter."})
                        return
                local_s3.put_object_bytes(bucket, s3_key, raw_body)
                self._send_response_dict(200, {"ETag": '"local-etag"'}, b"")
                return

            body_text: str | None = raw_body.decode("utf-8", errors="replace") if raw_body else None
            path_params: dict[str, str] = {}
            if path.startswith("/resumes/") and path not in {"/resumes/upload-url", "/resumes/analyze"}:
                path_params["resumeId"] = path.split("/resumes/", 1)[1].strip("/")

            event = {
                "requestContext": {"http": {"method": method}, "stage": "$default"},
                "rawPath": path,
                "headers": {k: v for k, v in self.headers.items()},
                "queryStringParameters": query_params,
                "pathParameters": path_params,
                "body": body_text,
                "isBase64Encoded": False,
            }

            try:
                if path in {"/health", "/auth/register", "/auth/login"}:
                    result = app.auth_handler(event)
                elif path in {"/resumes/upload-url", "/resumes/analyze", "/resumes"} or path.startswith("/resumes/"):
                    result = app.resume_handler(event)
                elif path == "/chat":
                    result = app.chat_handler(event)
                else:
                    self._send_json(404, {"error": f"Route not found: {method} {path}"})
                    return
            except Exception as exc:  # pragma: no cover - defensive runtime fallback
                logger.exception("Unhandled error while executing Lambda handler")
                self._send_json(500, {"error": f"Internal server error: {exc}"})
                return

            status_code = int(result.get("statusCode", 500))
            resp_headers = dict(result.get("headers") or {})
            resp_body = str(result.get("body", "")).encode("utf-8")
            self._send_response_dict(status_code, resp_headers, resp_body)

        def do_OPTIONS(self) -> None:
            self._dispatch("OPTIONS")

        def do_GET(self) -> None:
            self._dispatch("GET")

        def do_POST(self) -> None:
            self._dispatch("POST")

        def do_PUT(self) -> None:
            self._dispatch("PUT")

        def do_DELETE(self) -> None:
            self._dispatch("DELETE")

    return LambdaHttpRequestHandler


def create_server(
    host: str | None = None,
    port: int | None = None,
    use_mocks: bool | None = None,
) -> tuple[ThreadingHTTPServer, dict[str, Any]]:
    bind_host = host or os.environ.get("LOCAL_HOST", "127.0.0.1")
    bind_port = int(port if port is not None else os.environ.get("LOCAL_PORT", "8000"))
    mocks_enabled = (
        use_mocks
        if use_mocks is not None
        else os.environ.get("USE_LOCAL_AWS_MOCKS", "1").strip() != "0"
    )

    local_s3: LocalS3Client | None = None
    state: dict[str, Any] = {"mode": "aws"}

    if mocks_enabled:
        local_ddb = LocalDynamoResource()
        local_s3 = LocalS3Client(base_url=f"http://{bind_host}:{bind_port}")
        local_cw = LocalCloudWatchClient()

        app.get_dynamodb_resource = lambda: local_ddb  # type: ignore[assignment]
        app.get_s3_client = lambda: local_s3  # type: ignore[assignment]
        app.get_cloudwatch_client = lambda: local_cw  # type: ignore[assignment]
        state = {"mode": "offline_mocks", "ddb": local_ddb, "s3": local_s3, "cw": local_cw}

    server = ThreadingHTTPServer((bind_host, bind_port), make_handler_class(local_s3))
    if local_s3 is not None:
        actual_host, actual_port = server.server_address
        local_s3.base_url = f"http://{actual_host}:{actual_port}"
    return server, state


def main() -> None:
    server, state = create_server()
    host, port = server.server_address
    mode_label = (
        "OFFLINE LOCAL MODE (in-memory DynamoDB, S3, and CloudWatch mocks)"
        if state["mode"] == "offline_mocks"
        else "AWS MODE (real boto3 clients)"
    )
    print(f"ResumeRanker local server listening at http://{host}:{port}")
    print(f"Mode: {mode_label}")
    print("Press Ctrl+C to stop.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down local server...")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
