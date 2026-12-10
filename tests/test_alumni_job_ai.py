import json
import http.client
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

import alumni_job_ai
import portal_server


class Response:
    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def read(self, _limit):
        answer = {"title": "产品经理", "work_location": "北京", "attendance_mode": "线下",
                  "job_categories": ["日常实习", "无效选项"], "min_days_per_week": "3天",
                  "latest_arrival_date": "2026-02-30"}
        return json.dumps({"choices": [{"message": {"content": json.dumps(answer)}}]}).encode()


class Opener:
    def open(self, _request, timeout):
        assert timeout == 90
        return Response()


class AlumniJobAiTests(unittest.TestCase):
    def test_alumni_portal_parse_endpoint(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), portal_server.Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with patch.object(portal_server, "ORIGIN", f"http://127.0.0.1:{server.server_port}"), \
                 patch.object(portal_server, "ORIGIN_HOST", f"127.0.0.1:{server.server_port}"), \
                 patch.object(portal_server.Handler, "_identity", return_value={"role": "alumni", "id": "test"}), \
                 patch.object(portal_server, "parse_job", return_value={"fields": {"title": "产品经理"}}) as parse:
                connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=5)
                connection.request("POST", "/api/alumni/job-parse", body=json.dumps({"body": "招聘产品经理"}), headers={
                    "Origin": f"http://127.0.0.1:{server.server_port}", "X-AR-Portal": "1", "Content-Type": "application/json",
                })
                response = connection.getresponse()
                result = json.loads(response.read())
                connection.close()
            self.assertEqual(response.status, 200)
            self.assertEqual(result["fields"]["title"], "产品经理")
            parse.assert_called_once_with("招聘产品经理")
        finally:
            server.shutdown()
            server.server_close()

    def test_independent_settings_and_environment_override(self):
        class Keyring:
            def __init__(self):
                self.secret = ""
            def get_password(self, service, account):
                self.assert_service(service, account)
                return self.secret
            def set_password(self, service, account, secret):
                self.assert_service(service, account)
                self.secret = secret
            def assert_service(self, service, account):
                assert service == alumni_job_ai.SERVICE and account == alumni_job_ai.ACCOUNT
        keyring = Keyring()
        with tempfile.TemporaryDirectory() as folder, \
             patch.object(alumni_job_ai, "CONFIG", Path(folder) / "job_ai.json"), \
             patch.object(alumni_job_ai, "_keyring", return_value=keyring):
            saved = alumni_job_ai.save_settings({"base_url": "https://ai.example.com/v1", "model": "job-model", "prompt": "只提取 JD", "api_key": "secret"})
            self.assertEqual(saved["model"], "job-model")
            self.assertTrue(saved["has_key"])
            self.assertNotIn("secret", alumni_job_ai.CONFIG.read_text(encoding="utf-8"))
            with patch.dict("os.environ", {"ALUMNI_JOB_AI_BASE_URL": "https://server.example.com/v1", "ALUMNI_JOB_AI_MODEL": "server-model", "ALUMNI_JOB_AI_API_KEY": "server-key"}):
                self.assertEqual(alumni_job_ai.read_settings()["model"], "server-model")
                with self.assertRaises(ValueError):
                    alumni_job_ai.save_settings({})

    def test_extracts_only_valid_explicit_fields(self):
        settings = {"base_url": "https://ai.example.com/v1", "model": "job-model", "prompt": "只提取原文", "has_key": True}
        with patch.object(alumni_job_ai, "read_settings", return_value=settings), \
             patch.object(alumni_job_ai, "_key", return_value="test-key"), \
             patch.object(alumni_job_ai.urllib.request, "build_opener", return_value=Opener()):
            result = alumni_job_ai.parse_job("招聘产品经理，地点北京，每周到岗三天")
        self.assertEqual(result["fields"], {"title": "产品经理", "work_location": "北京", "attendance_mode": "线下",
                                            "job_categories": ["日常实习"], "min_days_per_week": "3天"})

    def test_rejects_empty_or_oversized_source(self):
        for text in ("", "x" * 12001):
            with self.assertRaises(ValueError):
                alumni_job_ai.parse_job(text)

    def test_location_is_limited_to_city_level(self):
        cases = {
            "上海徐汇区古美路1528号A6幢10楼": "上海",
            "北京市海淀区中关村大街": "北京",
            "浙江省杭州市西湖区文三路": "杭州",
            "北京／上海市徐汇区": "北京、上海",
            "杭州": "杭州",
            "朝阳区建国路88号": "",
            "徐汇": "",
        }
        for location, expected in cases.items():
            with self.subTest(location=location):
                self.assertEqual(alumni_job_ai._city_only_location(location), expected)


if __name__ == "__main__":
    unittest.main()
