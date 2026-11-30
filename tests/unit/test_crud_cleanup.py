"""업로드 실패와 cleanup 실패의 판정/비밀값 제거를 네트워크 없이 검증한다."""

import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import Mock, patch

from botocore.exceptions import ClientError

from scripts import crud_demo


class CrudCleanupTests(unittest.TestCase):
    def execute_failure(self, fail_cleanup):
        client = Mock()
        client.put_object.side_effect = ClientError(
            {"Error": {"Code": "InternalError", "Message": "do-not-log-this-value"}}, "PutObject")
        if fail_cleanup:
            client.delete_object.side_effect = ClientError(
                {"Error": {"Code": "AccessDenied"}}, "DeleteObject")
            client.delete_bucket.side_effect = ClientError(
                {"Error": {"Code": "BucketNotEmpty"}}, "DeleteBucket")
        output = io.StringIO()
        with tempfile.TemporaryDirectory() as directory:
            report_path = Path(directory) / "result.json"
            with patch.object(crud_demo, "REPORT", report_path), \
                    patch.object(crud_demo, "S3Client", return_value=client), \
                    patch.object(crud_demo.S3Settings, "from_env"), redirect_stdout(output):
                self.assertEqual(crud_demo.run(), 1)
            report = json.loads(report_path.read_text())
            self.assertNotIn("do-not-log-this-value", report_path.read_text() + output.getvalue())
        client.delete_object.assert_called_once_with(report["bucket"], "sample.bin")
        client.delete_bucket.assert_called_once_with(report["bucket"])
        client.close.assert_called_once()
        self.assertTrue(report["bucket"].startswith("phase03-"))
        self.assertEqual(report["outcome"], "FAIL")
        self.assertEqual(report["error"]["code"], "InternalError")
        return report

    def test_upload_failure_still_cleans_owned_resources(self):
        self.assertEqual(self.execute_failure(False)["cleanup"], "PASS")

    def test_cleanup_failure_does_not_hide_primary_failure(self):
        self.assertEqual(self.execute_failure(True)["cleanup"], "FAIL")
