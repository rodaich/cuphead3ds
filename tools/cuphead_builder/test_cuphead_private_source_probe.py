from io import BytesIO
import unittest
from urllib.error import HTTPError

from tools.cuphead_builder.cuphead_private_source_probe import HttpsRedirect, probe


class FakeResponse(BytesIO):
    status = 206
    headers = {"Content-Range": "bytes 0-7/1000000"}

    def geturl(self):
        return "https://example.test/private"

    def read(self, size=-1):
        if size != 8:
            raise AssertionError("must not read more than the prefix")
        return super().read(size)


class PrivateSourceProbeTests(unittest.TestCase):
    def test_accepts_prefix_without_requiring_full_transfer(self):
        def opening(request, *, timeout):
            self.assertEqual(request.get_header("Range"), "bytes=0-7")
            self.assertEqual(request.get_header("Accept-encoding"), "identity")
            self.assertEqual(timeout, 12)
            return FakeResponse(b"PK\x03\x04restNOT_READ")
        self.assertEqual(probe("https://example.test/file", opening), "prefix_zip")

    def test_classifies_header_even_if_range_ignored(self):
        response = FakeResponse(b"UnityFS\x00unread")
        response.status = 200
        self.assertEqual(probe("https://example.test/file", lambda *a, **kw: response), "prefix_unityfs")

    def test_wrong_range_and_landing_page_do_not_count_as_archive(self):
        wrong = FakeResponse(b"PK\x03\x04rest")
        wrong.headers = {"Content-Range": "bytes 1-8/9000"}
        self.assertEqual(probe("https://example.test/file", lambda *a, **kw: wrong), "unexpected_range")
        self.assertEqual(probe("https://example.test/file", lambda *a, **kw: FakeResponse(b"<html>..!")),
                         "prefix_unrecognized")

    def test_fixed_error_labels_and_refused_schemes(self):
        def fail(*a, **kw):
            raise HTTPError("https://example.test/?secret",500,"sensitive",None,None)
        self.assertEqual(probe("https://example.test/?secret",fail), "http_500")
        self.assertEqual(probe("http://example.test/"), "url_refused")
        self.assertEqual(probe("https://user:pass@example.test/"), "url_refused")
        self.assertEqual(probe(""), "not_configured")
        with self.assertRaises(ValueError):
            HttpsRedirect().redirect_request(None,None,302,"",None,"http://example.test/")
