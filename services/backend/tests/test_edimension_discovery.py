"""Offline discovery regressions using invented courses and responses only."""

import unittest
from types import SimpleNamespace

from unitflow.adapters.edimension.api import UltraApi
from unitflow.adapters.edimension.models import ConnectionState, Course, SyncError
from unitflow.adapters.edimension.session import response_status


BASE = "https://edimension.sutd.edu.sg"
ATTACHMENTS = BASE + "/learn/api/public/v1/courses/demo/contents/item/attachments"
UNSUPPORTED_MESSAGE = "The Content Item does not support file attachments"


class FakeResponse:
    def __init__(self, status=400, *, url=ATTACHMENTS, message=UNSUPPORTED_MESSAGE):
        self.status = status
        self.url = url
        self.headers = {"content-type": "application/json"}
        self.message = message

    def json(self):
        return {"status": self.status, "message": self.message}


class FakeSession:
    settings = SimpleNamespace(base_url=BASE)

    def __init__(self, unavailable_status=400, message=UNSUPPORTED_MESSAGE):
        self.unavailable_status = unavailable_status
        self.message = message

    def check_cancelled(self):
        pass

    def on_progress(self, _):
        pass

    def json(self, url):
        if url.endswith("contents?recursive=true"):
            return {"results": [
                {"id": "item", "title": "External reading",
                 "contentHandler": {"id": "resource/x-bb-externallink"}},
                {"id": "document", "title": "Week 1 slides",
                 "contentHandler": {"id": "resource/x-bb-document"}},
            ]}
        if url.endswith("/item/attachments"):
            response = FakeResponse(self.unavailable_status, url=url, message=self.message)
            raise SyncError(response_status(response, BASE))
        if url.endswith("/document/attachments"):
            return {"results": [{"id": "file", "fileName": "demo.pdf"}]}
        if url.endswith("/contents/document"):
            return {}
        raise AssertionError("Unexpected fake request")


class AttachmentResponseTests(unittest.TestCase):
    def test_exact_unsupported_attachment_response_has_distinct_code(self):
        status = response_status(FakeResponse(), BASE)
        self.assertEqual(status.code, "ATTACHMENTS_UNSUPPORTED")
        self.assertEqual(status.message, "This content type does not support file attachments.")

    def test_same_message_at_other_endpoints_remains_an_error(self):
        paths = (
            "/learn/api/public/v1/users/me",
            "/learn/api/public/v1/courses/demo/contents?recursive=true",
            "/learn/api/v1/courses/demo/contents/item/attachments",
            "/learn/api/public/v1/courses/demo/contents/item/attachments/file/download",
        )
        for path in paths:
            with self.subTest(path=path):
                status = response_status(FakeResponse(url=BASE + path), BASE)
                self.assertEqual(status.code, "SOURCE_RESPONSE")

    def test_other_bad_request_messages_are_not_silently_skipped(self):
        for message in ("Invalid request", UNSUPPORTED_MESSAGE + ".", ""):
            with self.subTest(message=message):
                status = response_status(FakeResponse(message=message), BASE)
                self.assertEqual(status.code, "SOURCE_RESPONSE")

    def test_only_http_400_can_mean_attachments_unsupported(self):
        for http_status in (401, 403, 404, 503):
            with self.subTest(http_status=http_status):
                status = response_status(FakeResponse(http_status), BASE)
                self.assertNotEqual(status.code, "ATTACHMENTS_UNSUPPORTED")
                self.assertNotEqual(status.state, ConnectionState.VALID)
                self.assertNotRegex(status.message, r"[\u4e00-\u9fff]")


class DiscoveryTests(unittest.TestCase):
    def test_unsupported_item_does_not_hide_later_document_attachment(self):
        api = UltraApi(FakeSession())
        files = api.discover([Course("demo", "Invented course")])
        self.assertEqual([ref.name for ref in files], ["demo.pdf"])
        self.assertFalse(any(error.get("fatal", True) for error in api.errors))

    def test_forbidden_item_still_reports_incomplete_and_keeps_later_attachment(self):
        api = UltraApi(FakeSession(403))
        files = api.discover([Course("demo", "Invented course")])
        self.assertEqual([ref.name for ref in files], ["demo.pdf"])
        self.assertEqual(len(api.errors), 1)
        self.assertEqual(api.errors[0]["stage"], "ATTACHMENTS")
        self.assertTrue(api.errors[0]["fatal"])

    def test_service_failure_still_aborts_for_retry(self):
        api = UltraApi(FakeSession(503))
        with self.assertRaises(SyncError) as raised:
            api.discover([Course("demo", "Invented course")])
        self.assertEqual(raised.exception.status.state, ConnectionState.NETWORK_ERROR)

    def test_unrelated_bad_request_still_aborts(self):
        api = UltraApi(FakeSession(message="Invalid request"))
        with self.assertRaises(SyncError) as raised:
            api.discover([Course("demo", "Invented course")])
        self.assertEqual(raised.exception.status.code, "SOURCE_RESPONSE")


if __name__ == "__main__":
    unittest.main()
