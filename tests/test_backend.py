"""
Local unit tests for ResumeRanker backend (mocked AWS services).

Run after installing backend dependencies:
    python3 -m pip install -r backend/requirements.txt
    python3 -m unittest discover -s tests -v
"""

import io
import json
import os
import sys
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import jwt
from botocore.exceptions import ClientError
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "backend")))

import app  # noqa: E402


def build_sample_pdf(
    text: str = "Alice Johnson Python AWS Lambda DynamoDB S3 5 years experience",
    pages: int = 1,
    encrypt_password: str | None = None,
) -> bytes:
    writer = PdfWriter()
    if pages == 0:
        buf = io.BytesIO()
        writer.write(buf)
        return buf.getvalue()

    font = DictionaryObject(
        {
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
        }
    )
    font_ref = writer._add_object(font)

    for idx in range(pages):
        page = writer.add_blank_page(width=612, height=792)
        if idx == 0 and text:
            page[NameObject("/Resources")] = DictionaryObject(
                {NameObject("/Font"): DictionaryObject({NameObject("/F1"): font_ref})}
            )
            stream = DecodedStreamObject()
            stream.set_data(f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET".encode("latin-1"))
            page[NameObject("/Contents")] = writer._add_object(stream)

    if encrypt_password:
        writer.encrypt(encrypt_password)

    buf = io.BytesIO()
    writer.write(buf)
    return buf.getvalue()


class FakeUsersTable:
    def __init__(self):
        self.items = {}

    def put_item(self, Item, ConditionExpression=None):
        email = Item["email"]
        if ConditionExpression and email in self.items:
            raise ClientError(
                {"Error": {"Code": "ConditionalCheckFailedException", "Message": "Exists"}},
                "PutItem",
            )
        self.items[email] = dict(Item)

    def get_item(self, Key):
        item = self.items.get(Key["email"])
        return {"Item": dict(item)} if item else {}


class FakeResumesTable:
    def __init__(self, page_size: int | None = None):
        self.items = {}
        self.page_size = page_size
        self.fail_delete = False
        self.query_calls = 0

    def put_item(self, Item, ConditionExpression=None):
        key = (Item["user_id"], Item["resume_id"])
        if ConditionExpression and key in self.items:
            raise ClientError(
                {"Error": {"Code": "ConditionalCheckFailedException", "Message": "Exists"}},
                "PutItem",
            )
        self.items[key] = dict(Item)

    def get_item(self, Key):
        item = self.items.get((Key["user_id"], Key["resume_id"]))
        return {"Item": dict(item)} if item else {}

    def query(self, **kwargs):
        self.query_calls += 1
        cond = kwargs.get("KeyConditionExpression")
        user_id = None
        if hasattr(cond, "_values") and len(cond._values) >= 2:
            user_id = cond._values[1]
        matched = sorted(
            [dict(v) for (uid, _rid), v in self.items.items() if uid == user_id],
            key=lambda x: x["resume_id"],
        )
        start_key = kwargs.get("ExclusiveStartKey")
        if start_key:
            start_idx = next(
                (i + 1 for i, item in enumerate(matched) if item["resume_id"] == start_key["resume_id"]),
                len(matched),
            )
            matched = matched[start_idx:]

        if self.page_size and len(matched) > self.page_size:
            page = matched[: self.page_size]
            last = page[-1]
            return {
                "Items": page,
                "LastEvaluatedKey": {"user_id": last["user_id"], "resume_id": last["resume_id"]},
            }
        return {"Items": matched}

    def delete_item(self, Key):
        if self.fail_delete:
            raise ClientError(
                {"Error": {"Code": "ProvisionedThroughputExceededException", "Message": "DDB down"}},
                "DeleteItem",
            )
        self.items.pop((Key["user_id"], Key["resume_id"]), None)


class FakeDynamoResource:
    def __init__(self, page_size: int | None = None):
        self.tables = {
            "test-users": FakeUsersTable(),
            "test-resumes": FakeResumesTable(page_size=page_size),
        }

    def Table(self, name):
        return self.tables[name]


class FakeS3Client:
    def __init__(self):
        self.objects = {}
        self.fail_delete = False

    def generate_presigned_url(self, ClientMethod, Params, ExpiresIn):
        extra = f"&contentLength={Params['ContentLength']}" if "ContentLength" in Params else ""
        return (
            f"https://example-s3.amazonaws.com/{Params['Bucket']}/{Params['Key']}"
            f"?expires={ExpiresIn}{extra}"
        )

    def get_object(self, Bucket, Key):
        if (Bucket, Key) not in self.objects:
            raise ClientError({"Error": {"Code": "NoSuchKey", "Message": "Not found"}}, "GetObject")
        data = self.objects[(Bucket, Key)]
        return {"ContentLength": len(data), "Body": io.BytesIO(data)}

    def delete_object(self, Bucket, Key):
        if self.fail_delete:
            raise ClientError({"Error": {"Code": "AccessDenied", "Message": "S3 delete failed"}}, "DeleteObject")
        self.objects.pop((Bucket, Key), None)


class FakeCloudWatchClient:
    def __init__(self):
        self.metrics = []

    def put_metric_data(self, Namespace, MetricData):
        self.metrics.append((Namespace, MetricData))


def make_event(method, path, body=None, headers=None, query=None, raw_body=None):
    if raw_body is not None:
        encoded_body = raw_body
    elif body is not None:
        encoded_body = json.dumps(body)
    else:
        encoded_body = None
    return {
        "requestContext": {"http": {"method": method}, "stage": "$default"},
        "rawPath": path,
        "headers": headers or {},
        "queryStringParameters": query or {},
        "body": encoded_body,
    }


class ResumeRankerBackendTests(unittest.TestCase):
    def setUp(self):
        os.environ["USERS_TABLE"] = "test-users"
        os.environ["RESUMES_TABLE"] = "test-resumes"
        os.environ["RESUMES_BUCKET"] = "test-bucket"
        os.environ["JWT_SECRET"] = "unit-test-secret-at-least-16-chars"
        os.environ["ALLOWED_ORIGIN"] = "*"
        self.fake_ddb = FakeDynamoResource()
        self.fake_s3 = FakeS3Client()
        self.fake_cw = FakeCloudWatchClient()
        self.patches = [
            patch.object(app, "get_dynamodb_resource", return_value=self.fake_ddb),
            patch.object(app, "get_s3_client", return_value=self.fake_s3),
            patch.object(app, "get_cloudwatch_client", return_value=self.fake_cw),
        ]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()

    def _register_and_token(self, email="recruiter@example.com"):
        resp = app.auth_handler(
            make_event(
                "POST",
                "/auth/register",
                {"fullName": "Alex Recruiter", "email": email, "password": "secret123"},
            )
        )
        self.assertEqual(resp["statusCode"], 201)
        return json.loads(resp["body"])

    def _upload_and_analyze(
        self,
        headers,
        filename,
        raw_bytes,
        job_role="AWS Cloud Engineer",
        required_skills="Python, AWS, Lambda, DynamoDB, S3",
    ):
        url_resp = app.resume_handler(
            make_event(
                "POST",
                "/resumes/upload-url",
                {"filename": filename, "fileSize": len(raw_bytes)},
                headers=headers,
            )
        )
        self.assertEqual(url_resp["statusCode"], 200)
        url_data = json.loads(url_resp["body"])
        self.fake_s3.objects[("test-bucket", url_data["s3Key"])] = raw_bytes

        analyze_resp = app.resume_handler(
            make_event(
                "POST",
                "/resumes/analyze",
                {
                    "resumeId": url_data["resumeId"],
                    "s3Key": url_data["s3Key"],
                    "filename": filename,
                    "jobRole": job_role,
                    "requiredSkills": required_skills,
                },
                headers=headers,
            )
        )
        return url_data, analyze_resp

    def test_health_register_duplicate_and_login(self):
        health = app.auth_handler(make_event("GET", "/health"))
        self.assertEqual(health["statusCode"], 200)

        reg = self._register_and_token()
        self.assertIn("token", reg)

        dup = app.auth_handler(
            make_event(
                "POST",
                "/auth/register",
                {"fullName": "Alex", "email": "recruiter@example.com", "password": "secret123"},
            )
        )
        self.assertEqual(dup["statusCode"], 409)

        bad_login = app.auth_handler(
            make_event(
                "POST",
                "/auth/login",
                {"email": "recruiter@example.com", "password": "wrongpassword"},
            )
        )
        self.assertEqual(bad_login["statusCode"], 401)

        good_login = app.auth_handler(
            make_event(
                "POST",
                "/auth/login",
                {"email": "recruiter@example.com", "password": "secret123"},
            )
        )
        self.assertEqual(good_login["statusCode"], 200)

    def test_password_max_72_utf8_bytes_enforced(self):
        long_ascii = "a" * 73
        reg_resp = app.auth_handler(
            make_event(
                "POST",
                "/auth/register",
                {"fullName": "Long Pass", "email": "long@example.com", "password": long_ascii},
            )
        )
        self.assertEqual(reg_resp["statusCode"], 400)
        self.assertIn("72", json.loads(reg_resp["body"])["error"])

        # 19 4-byte emojis = 76 UTF-8 bytes (< 72 chars in str len, > 72 bytes!)
        long_utf8 = "🔒" * 19
        login_resp = app.auth_handler(
            make_event(
                "POST",
                "/auth/login",
                {"email": "long@example.com", "password": long_utf8},
            )
        )
        self.assertEqual(login_resp["statusCode"], 400)

    def test_expired_and_malformed_jwt_and_invalid_json_bodies(self):
        expired_token = jwt.encode(
            {
                "sub": "usr_123",
                "email": "a@b.com",
                "exp": int((datetime.now(timezone.utc) - timedelta(minutes=5)).timestamp()),
            },
            os.environ["JWT_SECRET"],
            algorithm="HS256",
        )
        exp_resp = app.resume_handler(
            make_event("GET", "/resumes", headers={"Authorization": f"Bearer {expired_token}"})
        )
        self.assertEqual(exp_resp["statusCode"], 401)
        self.assertIn("expired", json.loads(exp_resp["body"])["error"].lower())

        bad_jwt_resp = app.chat_handler(
            make_event("POST", "/chat", {"message": "hi"}, headers={"Authorization": "Bearer not.a.jwt"})
        )
        self.assertEqual(bad_jwt_resp["statusCode"], 401)

        auth = self._register_and_token()
        headers = {"Authorization": f"Bearer {auth['token']}"}

        # Malformed JSON & non-dictionary JSON bodies across handlers
        for handler, path in [
            (app.auth_handler, "/auth/login"),
            (app.resume_handler, "/resumes/upload-url"),
            (app.chat_handler, "/chat"),
        ]:
            malformed = handler(make_event("POST", path, headers=headers, raw_body="{broken-json"))
            self.assertEqual(malformed["statusCode"], 400)
            self.assertEqual(malformed["headers"].get("Access-Control-Allow-Origin"), "*")

            non_dict = handler(make_event("POST", path, headers=headers, raw_body='["list","not","dict"]'))
            self.assertEqual(non_dict["statusCode"], 400)
            self.assertIn("JSON object", json.loads(non_dict["body"])["error"])

    def test_presigned_upload_analyze_rank_chat_and_delete(self):
        auth = self._register_and_token()
        headers = {"Authorization": f"Bearer {auth['token']}"}

        bad_ext = app.resume_handler(
            make_event("POST", "/resumes/upload-url", {"filename": "malware.exe"}, headers=headers)
        )
        self.assertEqual(bad_ext["statusCode"], 400)

        sample_path = os.path.join(
            os.path.dirname(__file__), "..", "sample_resumes", "alice_johnson_resume.txt"
        )
        with open(sample_path, "rb") as f:
            sample_bytes = f.read()

        url_data, analyze_resp = self._upload_and_analyze(headers, "alice.txt", sample_bytes)
        self.assertEqual(analyze_resp["statusCode"], 201)
        analyzed = json.loads(analyze_resp["body"])["resume"]
        self.assertEqual(analyzed["candidate_name"], "Alice Johnson")
        self.assertGreaterEqual(analyzed["match_score"], 85)
        # Batched CloudWatch metrics: 1 call for resume analysis with 2 metrics
        self.assertEqual(len(self.fake_cw.metrics), 1)
        self.assertEqual(len(self.fake_cw.metrics[0][1]), 2)

        list_resp = app.resume_handler(make_event("GET", "/resumes", headers=headers))
        self.assertEqual(list_resp["statusCode"], 200)
        resumes = json.loads(list_resp["body"])["resumes"]
        self.assertEqual(len(resumes), 1)
        self.assertEqual(resumes[0]["rank"], 1)

        chat_resp = app.chat_handler(
            make_event("POST", "/chat", {"message": "Who knows Python and AWS?"}, headers=headers)
        )
        self.assertEqual(chat_resp["statusCode"], 200)
        self.assertIn("Alice Johnson", json.loads(chat_resp["body"])["reply"])

        del_resp = app.resume_handler(
            make_event("DELETE", f"/resumes/{url_data['resumeId']}", headers=headers)
        )
        self.assertEqual(del_resp["statusCode"], 200)
        self.assertTrue(json.loads(del_resp["body"])["s3Deleted"])
        self.assertNotIn(("test-bucket", url_data["s3Key"]), self.fake_s3.objects)

    def test_cross_user_isolation_and_s3_key_resume_id_checks(self):
        user_a = self._register_and_token(email="usera@example.com")
        headers_a = {"Authorization": f"Bearer {user_a['token']}"}
        user_b = self._register_and_token(email="userb@example.com")
        headers_b = {"Authorization": f"Bearer {user_b['token']}"}

        sample_bytes = b"Alice Johnson\nalice@example.com\nPython, AWS, Lambda, S3, DynamoDB\n5 years experience"
        url_a, analyze_a = self._upload_and_analyze(headers_a, "alice.txt", sample_bytes)
        self.assertEqual(analyze_a["statusCode"], 201)

        # User B tries analyzing User A's S3 key -> 403 Forbidden
        cross_analyze = app.resume_handler(
            make_event(
                "POST",
                "/resumes/analyze",
                {
                    "resumeId": url_a["resumeId"],
                    "s3Key": url_a["s3Key"],
                    "filename": "alice.txt",
                },
                headers=headers_b,
            )
        )
        self.assertEqual(cross_analyze["statusCode"], 403)

        # User B cannot see User A's resumes in GET /resumes or POST /chat
        list_b = app.resume_handler(make_event("GET", "/resumes", headers=headers_b))
        self.assertEqual(json.loads(list_b["body"])["total"], 0)
        chat_b = app.chat_handler(make_event("POST", "/chat", {"message": "Who is top?"}, headers=headers_b))
        self.assertIn("No analyzed resumes", json.loads(chat_b["body"])["reply"])

        # User B cannot delete User A's resume -> 404
        del_b = app.resume_handler(
            make_event("DELETE", f"/resumes/{url_a['resumeId']}", headers=headers_b)
        )
        self.assertEqual(del_b["statusCode"], 404)

        # User A passes mismatched resumeId vs s3Key -> 400
        mismatch = app.resume_handler(
            make_event(
                "POST",
                "/resumes/analyze",
                {
                    "resumeId": "res_wrongid123",
                    "s3Key": url_a["s3Key"],
                    "filename": "alice.txt",
                },
                headers=headers_a,
            )
        )
        self.assertEqual(mismatch["statusCode"], 400)
        self.assertIn("resumeId", json.loads(mismatch["body"])["error"])

        # Reusing an existing resumeId with its matching key is blocked by DynamoDB conditional write -> 409
        # (Use different role/skills to bypass content duplicate check and hit PutItem ConditionExpression)
        reuse = app.resume_handler(
            make_event(
                "POST",
                "/resumes/analyze",
                {
                    "resumeId": url_a["resumeId"],
                    "s3Key": url_a["s3Key"],
                    "filename": "alice.txt",
                    "jobRole": "Staff Architect",
                    "requiredSkills": "Python, Terraform",
                },
                headers=headers_a,
            )
        )
        self.assertEqual(reuse["statusCode"], 409)

    def test_duplicate_resume_prevention_and_multi_role_allowed(self):
        auth = self._register_and_token()
        headers = {"Authorization": f"Bearer {auth['token']}"}
        resume_bytes = b"Jane Doe\njane@example.com\nPython, AWS, Lambda, S3, DynamoDB, React\n4 years experience"

        _, first = self._upload_and_analyze(
            headers, "jane.txt", resume_bytes, job_role="AWS Cloud Engineer", required_skills="Python, AWS"
        )
        self.assertEqual(first["statusCode"], 201)

        # Same file + same role + same skills -> 409 Conflict (and duplicate S3 object cleaned up)
        dup_url, dup_resp = self._upload_and_analyze(
            headers, "jane.txt", resume_bytes, job_role="AWS Cloud Engineer", required_skills="Python, AWS"
        )
        self.assertEqual(dup_resp["statusCode"], 409)
        self.assertNotIn(("test-bucket", dup_url["s3Key"]), self.fake_s3.objects)

        # Same file for a DIFFERENT role is legitimately allowed -> 201
        _, diff_role = self._upload_and_analyze(
            headers, "jane.txt", resume_bytes, job_role="Full Stack React Developer", required_skills="React, Python"
        )
        self.assertEqual(diff_role["statusCode"], 201)

    def test_upload_exceeding_5mb_rejected_at_url_and_analyze(self):
        auth = self._register_and_token()
        headers = {"Authorization": f"Bearer {auth['token']}"}

        too_big = app.MAX_RESUME_BYTES + 1
        url_reject = app.resume_handler(
            make_event(
                "POST",
                "/resumes/upload-url",
                {"filename": "huge.txt", "fileSize": too_big},
                headers=headers,
            )
        )
        self.assertEqual(url_reject["statusCode"], 400)

        # Even if client omitted fileSize when requesting upload-url, /analyze rejects > 5 MB and cleans up S3
        url_ok = app.resume_handler(
            make_event("POST", "/resumes/upload-url", {"filename": "huge.txt"}, headers=headers)
        )
        self.assertEqual(url_ok["statusCode"], 200)
        url_data = json.loads(url_ok["body"])
        self.fake_s3.objects[("test-bucket", url_data["s3Key"])] = b"A" * too_big

        analyze_big = app.resume_handler(
            make_event(
                "POST",
                "/resumes/analyze",
                {"resumeId": url_data["resumeId"], "s3Key": url_data["s3Key"], "filename": "huge.txt"},
                headers=headers,
            )
        )
        self.assertEqual(analyze_big["statusCode"], 400)
        self.assertNotIn(("test-bucket", url_data["s3Key"]), self.fake_s3.objects)

    def test_pdf_and_txt_content_validation(self):
        auth = self._register_and_token()
        headers = {"Authorization": f"Bearer {auth['token']}"}

        # Valid PDF succeeds
        valid_pdf = build_sample_pdf()
        _, ok_pdf = self._upload_and_analyze(headers, "valid.pdf", valid_pdf)
        self.assertEqual(ok_pdf["statusCode"], 201)

        # PNG disguised as .pdf -> rejected by magic-byte check
        _, fake_pdf = self._upload_and_analyze(headers, "fake.pdf", b"\x89PNG\r\n\x1a\n" + b"0" * 100)
        self.assertEqual(fake_pdf["statusCode"], 400)
        self.assertIn("%PDF-", json.loads(fake_pdf["body"])["error"])

        # Corrupted PDF -> rejected gracefully with 400
        _, corrupt_pdf = self._upload_and_analyze(headers, "corrupt.pdf", b"%PDF-1.7\ngarbage-not-a-pdf")
        self.assertEqual(corrupt_pdf["statusCode"], 400)

        # Encrypted PDF -> rejected with 400
        encrypted_pdf = build_sample_pdf(encrypt_password="secret")
        _, enc_resp = self._upload_and_analyze(headers, "locked.pdf", encrypted_pdf)
        self.assertEqual(enc_resp["statusCode"], 400)
        self.assertIn("Encrypted", json.loads(enc_resp["body"])["error"])

        # Empty (0-page) PDF and blank-text PDF -> rejected with 400
        zero_page_pdf = build_sample_pdf(pages=0)
        _, empty_pdf_resp = self._upload_and_analyze(headers, "empty_pages.pdf", zero_page_pdf)
        self.assertEqual(empty_pdf_resp["statusCode"], 400)

        blank_text_pdf = build_sample_pdf(text="", pages=1)
        _, blank_resp = self._upload_and_analyze(headers, "blank_text.pdf", blank_text_pdf)
        self.assertEqual(blank_resp["statusCode"], 400)

        # PDF > 25 pages -> rejected with 400
        over_limit_pdf = build_sample_pdf(pages=26)
        _, over_resp = self._upload_and_analyze(headers, "too_many_pages.pdf", over_limit_pdf)
        self.assertEqual(over_resp["statusCode"], 400)
        self.assertIn("25-page", json.loads(over_resp["body"])["error"])

        # Binary / null-byte .txt file -> rejected with 400
        _, bin_txt = self._upload_and_analyze(headers, "binary.txt", b"Hello\x00World\x00\x01\x02" * 5)
        self.assertEqual(bin_txt["statusCode"], 400)
        self.assertIn("binary", json.loads(bin_txt["body"])["error"].lower())

    def test_dynamodb_pagination_and_partial_delete_failures(self):
        # Configure FakeResumesTable to return at most 1 item per DynamoDB query page
        self.fake_ddb.tables["test-resumes"] = FakeResumesTable(page_size=1)
        auth = self._register_and_token()
        headers = {"Authorization": f"Bearer {auth['token']}"}

        created_ids = []
        for idx, name in enumerate(["Candidate One", "Candidate Two", "Candidate Three"], start=1):
            content = f"{name}\ncand{idx}@example.com\nPython, AWS, Lambda\n{idx} years experience".encode("utf-8")
            url_data, resp = self._upload_and_analyze(headers, f"cand{idx}.txt", content)
            self.assertEqual(resp["statusCode"], 201)
            created_ids.append((url_data["resumeId"], url_data["s3Key"]))

        resumes_table = self.fake_ddb.tables["test-resumes"]
        resumes_table.query_calls = 0
        listed = app.resume_handler(make_event("GET", "/resumes", headers=headers))
        self.assertEqual(listed["statusCode"], 200)
        body = json.loads(listed["body"])
        self.assertEqual(body["total"], 3)
        # 3 items with page_size=1 forces multiple paginated DynamoDB queries
        self.assertGreaterEqual(resumes_table.query_calls, 3)

        # Partial failure Case A: DynamoDB delete fails -> 500 and S3 object remains intact
        resumes_table.fail_delete = True
        fail_ddb_del = app.resume_handler(
            make_event("DELETE", f"/resumes/{created_ids[0][0]}", headers=headers)
        )
        self.assertEqual(fail_ddb_del["statusCode"], 500)
        self.assertIn(("test-bucket", created_ids[0][1]), self.fake_s3.objects)
        resumes_table.fail_delete = False

        # Partial failure Case B: DynamoDB delete succeeds, S3 delete fails -> 200 with warning, DB consistent
        self.fake_s3.fail_delete = True
        partial_s3_del = app.resume_handler(
            make_event("DELETE", f"/resumes/{created_ids[0][0]}", headers=headers)
        )
        self.assertEqual(partial_s3_del["statusCode"], 200)
        partial_body = json.loads(partial_s3_del["body"])
        self.assertTrue(partial_body["deleted"])
        self.assertFalse(partial_body["s3Deleted"])
        self.assertIn("warning", partial_body)

        after_listed = app.resume_handler(make_event("GET", "/resumes", headers=headers))
        self.assertEqual(json.loads(after_listed["body"])["total"], 2)

    def test_negative_skill_statements_and_short_skill_false_positives(self):
        resume_text = """
John R. Smith
john@example.com
+1 (555) 111-2222

Summary:
Go to market analyst and JavaScript developer. No prior experience with Python or Docker.
Never used Terraform. Not familiar with Kubernetes.
No experience with Go, but strong SQL and React.js skills.

Experience:
Frontend Engineer (2022 - 2025)
- Built dashboards in React.js and JavaScript with zero downtime.
- Section C: coordinated release notes and worked with R&D teams.
"""
        res = app.analyze_resume_text(
            resume_text,
            "john_r_smith.txt",
            job_role="Backend Engineer",
            required_skills=["Python", "Docker", "Terraform", "Kubernetes", "Go", "R", "C", "Java", "SQL", "React"],
        )
        skills_lower = {s.lower() for s in res["extracted_skills"]}
        self.assertNotIn("python", skills_lower)
        self.assertNotIn("docker", skills_lower)
        self.assertNotIn("terraform", skills_lower)
        self.assertNotIn("kubernetes", skills_lower)
        self.assertNotIn("go", skills_lower)
        self.assertNotIn("r", skills_lower)
        self.assertNotIn("c", skills_lower)
        self.assertNotIn("java", skills_lower)  # JavaScript must not trigger Java
        self.assertIn("sql", skills_lower)
        self.assertIn("react", skills_lower)
        self.assertIn("javascript", skills_lower)
        self.assertEqual(res["skill_evidence"].get("React"), "evidenced")
        self.assertEqual(res["skill_evidence"].get("SQL"), "listed")

        # Explicit short skills in a Skills list MUST match
        explicit_text = """
Jane Doe
jane@example.com

Technical Skills:
Go, R, C, Java, Machine Learning, Data Analysis, AWS Lambda, React.js
"""
        res2 = app.analyze_resume_text(
            explicit_text,
            "jane.txt",
            job_role="Systems Engineer",
            required_skills=["Go", "R", "C", "Java"],
        )
        for s in ["Go", "R", "C", "Java"]:
            self.assertIn(s, res2["matched_skills"])

    def test_multi_word_and_duplicate_skills(self):
        text = """
Priya Nair
priya@example.com

Technical Skills:
Python, Python, PYTHON, ML, React.js, Data Analysis, AWS Lambda, Lambda

Experience:
ML Engineer (2023 - 2025)
- Built Machine Learning and Data Analysis pipelines in Python on AWS Lambda.
"""
        res = app.analyze_resume_text(
            text,
            "priya.txt",
            job_role="AI Engineer",
            required_skills=["Python", "Machine Learning", "Data Analysis", "AWS Lambda", "React"],
        )
        self.assertEqual(len(res["extracted_skills"]), len({s.lower() for s in res["extracted_skills"]}))
        self.assertEqual(res["extracted_skills"].count("Python"), 1)
        self.assertIn("Machine Learning", res["matched_skills"])
        self.assertIn("Data Analysis", res["matched_skills"])
        self.assertIn("AWS Lambda", res["matched_skills"])
        self.assertIn("React", res["matched_skills"])
        self.assertEqual(res["skill_evidence"]["Python"], "evidenced")
        self.assertEqual(res["skill_evidence"]["React"], "listed")

    def test_education_vs_overlapping_and_missing_employment_dates(self):
        # 1. Only education dates (B.Tech 2018-2022) -> 0 work years
        edu_only = """
Rohan Verma
rohan@example.com

Education:
B.Tech in Computer Science (2018 - 2022)

Technical Skills:
Python, AWS
"""
        res_edu = app.analyze_resume_text(edu_only, "rohan.txt", required_skills=["Python", "AWS"])
        self.assertEqual(res_edu["experience_years"], 0)

        # 2. Overlapping employment dates (2020-2023 and 2021-2024 -> merged 2020-2024 = 5 yrs, not 6!)
        overlapping = """
Maya Lin
maya@example.com

Education:
B.S. Computer Science (2015 - 2019)

Experience:
Cloud Consultant (Jan 2021 - Jan 2024)
- Built AWS Lambda services in Python.
Software Engineer (Jan 2020 - Jan 2023)
- Built DynamoDB APIs.
"""
        res_ov = app.analyze_resume_text(overlapping, "maya.txt", required_skills=["Python", "AWS Lambda"])
        self.assertEqual(res_ov["experience_years"], 4)

        # 3. Missing employment dates -> 0 years (never invented)
        missing_dates = """
Sam Lee
sam@example.com

Experience:
Software Developer
- Worked on Python scripts.
"""
        res_missing = app.analyze_resume_text(missing_dates, "sam.txt", required_skills=["Python"])
        self.assertEqual(res_missing["experience_years"], 0)

    def test_unrelated_keywords_do_not_inflate_score_and_explanations_and_ties(self):
        req = ["AWS", "AWS Lambda", "DynamoDB", "Python"]

        # Buzzword-stuffed candidate missing all required skills
        unrelated = """
Buzz Candidate
buzz@example.com
+1 (555) 222-3333

Technical Skills:
React, Tailwind CSS, Vite, HTML, CSS, JavaScript, TypeScript, Angular, Vue, GraphQL, Docker, Kubernetes, Linux, SQL, MongoDB, Redis

Experience:
Frontend Engineer (2020 - 2025)
- Built React, Tailwind CSS, Vite, HTML, CSS, JavaScript, GraphQL interfaces.
"""
        res_unrel = app.analyze_resume_text(unrelated, "buzz.txt", job_role="AWS Engineer", required_skills=req)
        self.assertLess(res_unrel["match_score"], 25)
        self.assertEqual(res_unrel["score_breakdown"]["required_skills_score"], 0)
        self.assertEqual(res_unrel["score_breakdown"]["evidence_score"], 0)

        # Focused evidenced candidate scores much higher
        focused = """
Focused Candidate
focus@example.com
+1 (555) 333-4444

Education:
B.S. Computer Science

Experience:
Cloud Engineer (2022 - 2025)
- Built Python services on AWS and AWS Lambda backed by DynamoDB.
"""
        res_focus = app.analyze_resume_text(focused, "focus.txt", job_role="AWS Engineer", required_skills=req)
        self.assertGreater(res_focus["match_score"], 80)
        self.assertIn("Required Skills", res_focus["score_explanation"])
        self.assertIn("Practical Evidence", res_focus["score_explanation"])

        # Ranking ties & determinism: identical score -> tie-break by experience_years, then name
        auth = self._register_and_token(email="tie@example.com")
        headers = {"Authorization": f"Bearer {auth['token']}"}
        c1 = {
            "user_id": auth["user"]["userId"],
            "resume_id": "res_tie_b",
            "candidate_name": "Zed Tie",
            "match_score": 80,
            "experience_years": 2,
            "matched_skills": ["Python"],
            "evidenced_skills": ["Python"],
            "score_breakdown": {"evidenced_matched_count": 1},
            "job_role": "Cloud Engineer",
            "extracted_skills": ["Python"],
        }
        c2 = {
            "user_id": auth["user"]["userId"],
            "resume_id": "res_tie_a",
            "candidate_name": "Amy Tie",
            "match_score": 80,
            "experience_years": 4,
            "matched_skills": ["Python"],
            "evidenced_skills": ["Python"],
            "score_breakdown": {"evidenced_matched_count": 1},
            "job_role": "Cloud Engineer",
            "extracted_skills": ["Python"],
        }
        table = self.fake_ddb.tables["test-resumes"]
        table.put_item(c1)
        table.put_item(c2)

        listed_1 = json.loads(app.resume_handler(make_event("GET", "/resumes", headers=headers))["body"])["resumes"]
        listed_2 = json.loads(app.resume_handler(make_event("GET", "/resumes", headers=headers))["body"])["resumes"]
        self.assertEqual([r["candidate_name"] for r in listed_1], ["Amy Tie", "Zed Tie"])
        self.assertEqual([r["rank"] for r in listed_1], [1, 2])
        self.assertEqual(listed_1, listed_2)

    def test_chatbot_phase2_queries_and_unsupported_questions(self):
        sample_dir = os.path.join(os.path.dirname(__file__), "..", "sample_resumes")
        with open(os.path.join(sample_dir, "alice_johnson_resume.txt"), encoding="utf-8") as f_alice:
            alice_text = f_alice.read()
        with open(os.path.join(sample_dir, "bob_smith_resume.txt"), encoding="utf-8") as f_bob:
            bob_text = f_bob.read()

        c_alice = app.analyze_resume_text(
            alice_text,
            "alice.txt",
            job_role="AWS Cloud Engineer",
            required_skills=["Python", "AWS", "S3", "AWS Lambda", "DynamoDB"],
        )
        c_alice["job_role"] = "AWS Cloud Engineer"
        c_alice["resume_id"] = "res_1"

        c_bob = app.analyze_resume_text(
            bob_text,
            "bob.txt",
            job_role="AWS Cloud Engineer",
            required_skills=["Python", "AWS", "S3", "AWS Lambda", "DynamoDB"],
        )
        c_bob["job_role"] = "AWS Cloud Engineer"
        c_bob["resume_id"] = "res_2"

        pool = [c_alice, c_bob]

        # 1. Top candidate
        top_r = app.build_chatbot_reply("Who is the top candidate?", pool)
        self.assertIn("Alice Johnson", top_r["reply"])

        # 2. Multi-skill query
        skill_r = app.build_chatbot_reply("Which candidates have Python and AWS?", pool)
        self.assertIn("Alice Johnson", skill_r["reply"])
        self.assertIn("Bob Smith", skill_r["reply"])

        # 3. Most relevant experience
        exp_r = app.build_chatbot_reply("Who has the most relevant experience?", pool)
        self.assertIn("Alice Johnson", exp_r["reply"])
        self.assertIn("5 yr(s)", exp_r["reply"])

        # 4. Why did candidate receive this score
        why_r = app.build_chatbot_reply("Why did Bob Smith receive this score?", pool)
        self.assertIn("Bob Smith", why_r["reply"])
        self.assertIn("Required Skills", why_r["reply"])

        # 5. Unsupported / out-of-scope question handled honestly
        unk_r = app.build_chatbot_reply("What is the weather in Tokyo tomorrow?", pool)
        self.assertIn("only answer questions about your uploaded candidates", unk_r["reply"].lower())
        self.assertEqual(unk_r["matchedCandidates"], [])

    def test_phase3_evidence_weighting_education_dates_and_recruiter_filter(self):
        req = ["Python", "AWS", "AWS Lambda", "DynamoDB"]

        # 1. Listed-only gets 50% of required_skills_score and 0/15 practical evidence
        listed_resume = """
Listed Candidate
listed@example.com

Education:
B.Sc. in Computer Science (2019 - 2022)

Technical Skills:
Python, AWS, AWS Lambda, DynamoDB
"""
        res_listed = app.analyze_resume_text(listed_resume, "listed.txt", required_skills=req)
        self.assertIn("B.Sc.", res_listed["education"])
        self.assertEqual(res_listed["experience_years"], 0)
        self.assertEqual(res_listed["score_breakdown"]["required_skills_score"], 28)  # round(55 * 0.5)
        self.assertEqual(res_listed["score_breakdown"]["evidence_score"], 0)
        self.assertEqual(res_listed["profile_completeness"]["points"], 4)  # email 2 + edu 2, no phone

        # 2. Recruiter / JD-writing must not grant evidenced skills or full experience credit
        recruiter_resume = """
Recruiter Candidate
rec@example.com
+1 (555) 999-0000

Education:
M.Sc. Management (2016 - 2018)

Experience:
Senior Technical Recruiter (2020 - 2025)
- Recruited engineers specializing in Python, AWS, AWS Lambda, and DynamoDB.
- Drafted job descriptions referencing Python and AWS Lambda.
"""
        res_rec = app.analyze_resume_text(recruiter_resume, "recruiter.txt", required_skills=req)
        self.assertEqual(res_rec["evidenced_skills"], [])
        self.assertEqual(res_rec["experience_years"], 5)
        self.assertLess(res_rec["score_breakdown"]["experience_score"], 3)
        self.assertEqual(res_rec["recommendation"], "Needs Review")

        # 3. Year-only range 2022-2025 equals 3 years (matching Jan 2022 - Jan 2025)
        year_only = """
Dev One
dev1@example.com
Experience:
Cloud Engineer (2022 - 2025)
- Built Python services on AWS Lambda and DynamoDB.
"""
        month_level = """
Dev Two
dev2@example.com
Experience:
Cloud Engineer (Jan 2022 - Jan 2025)
- Built Python services on AWS Lambda and DynamoDB.
"""
        self.assertEqual(
            app.analyze_resume_text(year_only, "d1.txt", required_skills=req)["experience_years"],
            3,
        )
        self.assertEqual(
            app.analyze_resume_text(month_level, "d2.txt", required_skills=req)["experience_years"],
            3,
        )

    def test_phase3_analytics_skill_gaps_empty_and_chatbot_capabilities(self):
        # Empty dataset checks
        empty_analytics = app.compute_pool_analytics([])
        self.assertEqual(empty_analytics["total_candidates"], 0)
        self.assertEqual(empty_analytics["fit_distribution"]["strong_fit"], 0)
        self.assertEqual(empty_analytics["most_missing_skills"], [])

        auth = self._register_and_token(email="analytics@example.com")
        headers = {"Authorization": f"Bearer {auth['token']}"}
        empty_list_resp = json.loads(app.resume_handler(make_event("GET", "/resumes", headers=headers))["body"])
        self.assertEqual(empty_list_resp["total"], 0)
        self.assertEqual(empty_list_resp["analytics"]["total_candidates"], 0)

        # Upload 2 candidates and verify real backend analytics + skill gaps
        c1_bytes = (
            b"Alice Leader\nalice@example.com\n+1 (555) 111-1111\n"
            b"Education:\nB.S. CS\nExperience:\nCloud Engineer (Jan 2021 - Jan 2026)\n"
            b"- Built Python AWS Lambda and DynamoDB pipelines on AWS S3.\n"
        )
        c2_bytes = (
            b"Bob Junior\nbob@example.com\n"
            b"Education:\nBSc IT\nTechnical Skills:\nPython, AWS\n"
            b"Experience:\nSupport Analyst (2023 - 2025)\n- Handled office support tickets.\n"
        )
        _, r1 = self._upload_and_analyze(
            headers, "alice.txt", c1_bytes, required_skills="Python, AWS, AWS Lambda, DynamoDB, AWS SAM"
        )
        _, r2 = self._upload_and_analyze(
            headers, "bob.txt", c2_bytes, required_skills="Python, AWS, AWS Lambda, DynamoDB, AWS SAM"
        )
        self.assertEqual(r1["statusCode"], 201)
        self.assertEqual(r2["statusCode"], 201)

        listed_body = json.loads(app.resume_handler(make_event("GET", "/resumes", headers=headers))["body"])
        analytics = listed_body["analytics"]
        self.assertEqual(analytics["total_candidates"], 2)
        self.assertEqual(analytics["fit_distribution"]["strong_fit"], 1)
        self.assertEqual(analytics["fit_distribution"]["weak_fit"], 1)
        self.assertGreater(analytics["average_match_score"], 0)
        self.assertGreater(analytics["average_experience_years"], 0)
        missing_names = [m["skill"] for m in analytics["most_missing_skills"]]
        self.assertIn("AWS SAM", missing_names)

        # Chatbot Phase E queries via HTTP handler
        for prompt, expected in [
            ("Why is this candidate ranked first?", "Alice Leader"),
            ("Which candidates have the highest practical evidence?", "Alice Leader"),
            ("Which skills are most commonly missing?", "AWS SAM"),
            ("What skills are missing from Bob Junior?", "AWS Lambda"),
            ("Show candidates above 70", "Alice Leader"),
            ("Compare Alice Leader and Bob Junior", "Alice Leader vs Bob Junior"),
        ]:
            chat_resp = app.chat_handler(make_event("POST", "/chat", {"message": prompt}, headers=headers))
            self.assertEqual(chat_resp["statusCode"], 200)
            self.assertIn(expected, json.loads(chat_resp["body"])["reply"])


if __name__ == "__main__":
    unittest.main()
