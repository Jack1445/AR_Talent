import base64
import http.client
import threading
import unittest
from http.server import ThreadingHTTPServer
from unittest.mock import patch

import web_server


def basic(password: str) -> dict:
    token = base64.b64encode(f"admin:{password}".encode("utf-8")).decode("ascii")
    return {"Authorization": f"Basic {token}"}


class AdminAuthGateTests(unittest.TestCase):
    PASSWORD = "test-password-7Qz"

    def setUp(self):
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), web_server.Handler)
        port = self.server.server_port
        self.patches = [
            patch.object(web_server, "ADMIN_PASSWORD", self.PASSWORD),
            patch.object(web_server, "ORIGIN_HOST", f"127.0.0.1:{port}"),
        ]
        for item in self.patches:
            item.start()
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.port = port

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        for item in self.patches:
            item.stop()

    def get(self, path: str, headers: dict | None = None):
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        connection.request("GET", path, headers=headers or {})
        response = connection.getresponse()
        body = response.read()
        connection.close()
        return response, body

    def test_admin_page_requires_basic_auth(self):
        response, _ = self.get("/admin/")
        self.assertEqual(response.status, 401)
        self.assertIn("Basic", response.getheader("WWW-Authenticate"))

    def test_wrong_password_is_rejected(self):
        response, _ = self.get("/admin/", basic("wrong"))
        self.assertEqual(response.status, 401)

    def test_correct_password_serves_admin_under_prefix(self):
        response, body = self.get("/admin/", basic(self.PASSWORD))
        self.assertEqual(response.status, 200)
        self.assertIn("text/html", response.getheader("Content-Type"))
        self.assertIn(b"<html", body.lower())

    def test_admin_api_is_gated_too(self):
        response, _ = self.get("/admin/api/accounts")
        self.assertEqual(response.status, 401)

    def test_alumni_job_ai_page_and_settings_are_gated(self):
        response, _ = self.get("/admin/alumni-job-ai.html")
        self.assertEqual(response.status, 401)
        response, body = self.get("/admin/alumni-job-ai.html", basic(self.PASSWORD))
        self.assertEqual(response.status, 200)
        self.assertIn("校友 JD 解析 AI".encode(), body)
        with patch.object(web_server, "read_alumni_job_settings", return_value={"model": "test-model"}):
            response, body = self.get("/admin/api/alumni-job-ai-config", basic(self.PASSWORD))
        self.assertEqual(response.status, 200)
        self.assertIn(b"test-model", body)

    def test_bare_admin_path_redirects_to_trailing_slash(self):
        response, _ = self.get("/admin", basic(self.PASSWORD))
        self.assertEqual(response.status, 301)
        self.assertEqual(response.getheader("Location"), "/admin/")

    def test_health_probe_needs_no_credentials(self):
        response, _ = self.get("/up")
        self.assertEqual(response.status, 200)

    def test_startup_refuses_non_loopback_bind_without_password(self):
        with patch.object(web_server, "HOST", "0.0.0.0"), patch.object(web_server, "ADMIN_PASSWORD", ""):
            with self.assertRaises(SystemExit):
                web_server.main()


if __name__ == "__main__":
    unittest.main()
