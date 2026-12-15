import json
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import 서버 as srv  # noqa: E402


class TestRunningJobBanner(unittest.TestCase):
    def setUp(self):
        self._orig_running = dict(srv.RUNNING)
        self._orig_jobs = dict(srv.JOBS)
        self._orig_batches = dict(srv.BATCHES)

    def tearDown(self):
        srv.RUNNING.clear()
        srv.RUNNING.update(self._orig_running)
        srv.JOBS.clear()
        srv.JOBS.update(self._orig_jobs)
        srv.BATCHES.clear()
        srv.BATCHES.update(self._orig_batches)

    def test_running_job_summary_none_when_idle(self):
        srv.RUNNING["id"] = None
        srv.JOBS.clear()
        srv.BATCHES.clear()
        self.assertIsNone(srv._running_job_summary())
        st = srv.state_payload()
        self.assertIn("runningJob", st)
        self.assertIsNone(st["runningJob"])

    def test_running_job_summary_for_single_job(self):
        j = srv.Job("백제 한성 함락", 5)
        j.status = "running"
        j.step = 3
        j.message = "장면 그림 생성 중 (3/10)"
        srv.JOBS[j.id] = j
        srv.RUNNING["id"] = j.id
        rj = srv._running_job_summary()
        self.assertIsNotNone(rj)
        self.assertEqual(rj["kind"], "job")
        self.assertEqual(rj["id"], j.id)
        self.assertEqual(rj["title"], "백제 한성 함락")
        self.assertIn("장면 그림 생성 중", rj["message"])

    def test_running_job_summary_for_batch_job(self):
        b = srv.BatchJob([{"title": "475년 백제 한성 함락"}], 5, {}, {"action": "local", "label": "저장"})
        b.status = "running"
        b.message = "1편 제작 중"
        srv.BATCHES[b.id] = b
        srv.RUNNING["id"] = b.id
        rj = srv._running_job_summary()
        self.assertIsNotNone(rj)
        self.assertEqual(rj["kind"], "batch")
        self.assertEqual(rj["id"], b.id)
        self.assertEqual(rj["title"], "475년 백제 한성 함락")

    def test_index_html_has_live_job_banner(self):
        with open(os.path.join(ROOT, "index.html"), "r", encoding="utf-8") as f:
            html = f.read()
        self.assertIn('id="liveJobBanner"', html)
        self.assertIn("function renderRunningJob(", html)
        self.assertIn("renderRunningJob(s.runningJob)", html)
        self.assertIn("renderRunningJob(r.runningJob)", html)


if __name__ == "__main__":
    unittest.main()
