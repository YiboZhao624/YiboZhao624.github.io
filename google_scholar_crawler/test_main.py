import contextlib
import io
import json
import os
from pathlib import Path
import tempfile
import traceback
import unittest
from datetime import datetime, timedelta
from unittest.mock import Mock, patch

import requests

import main as crawler


def page(pub_id="paper1", more=False, total="1,001"):
    stats = "".join(f'<td class="gsc_rsb_std">{v}</td>' for v in [total, "100", "5", "4", "2", "1"])
    return f"""
    <h3 id="gsc_prf_in">Example Author</h3>
    <table id="gsc_rsb_st"><tr>{stats}</tr></table>
    <table><tbody id="gsc_a_b"><tr class="gsc_a_tr">
      <td><a class="gsc_a_at" href="/citations?citation_for_view=example:{pub_id}">Example Paper</a></td>
      <td><a class="gsc_a_ac" href="/scholar?cites=123">12</a></td>
      <td class="gsc_a_y">2026</td>
    </tr></tbody></table>
    <button id="gsc_bpf_more" {'' if more else 'disabled'}>Show more</button>
    """


def response(html="", status=200):
    result = requests.Response()
    result.status_code = status
    result.url = crawler.SCHOLAR_URL
    result._content = html.encode("utf-8")
    result.encoding = "utf-8"
    return result


class CrawlerTests(unittest.TestCase):
    def test_complete_profile_and_publication_schema(self):
        session = Mock()
        session.get.return_value = response(page())
        author = crawler.fetch_author(session, "example")
        self.assertEqual(author["name"], "Example Author")
        self.assertEqual(author["citedby"], 1001)
        self.assertEqual(author["publications"]["example:paper1"]["num_citations"], 12)
        self.assertEqual(author["publications"]["example:paper1"]["bib"]["pub_year"], "2026")
        self.assertIn("updated", author)
        self.assertEqual(session.get.call_count, 1)

    def test_pagination(self):
        session = Mock()
        session.get.side_effect = [response(page(more=True)), response(page(pub_id="paper2"))]
        author = crawler.fetch_author(session, "example")
        self.assertEqual(len(author["publications"]), 2)
        self.assertEqual(session.get.call_args.kwargs["params"]["cstart"], 100)

    def test_explicit_restrictions_do_not_retry(self):
        for result in [response(status=429), response(status=403), response(status=503), response("Our systems have detected unusual traffic"), response('<form id="captcha-form"></form>')]:
            with self.subTest(status=result.status_code, text=result.text):
                session = Mock()
                session.get.return_value = result
                with self.assertRaises(crawler.ScholarUnavailable):
                    crawler.fetch_author(session, "example")
                self.assertEqual(session.get.call_count, 1)

    def test_network_timeout_is_temporary(self):
        session = Mock()
        session.get.side_effect = requests.Timeout()
        with self.assertRaises(crawler.ScholarUnavailable):
            crawler.fetch_author(session, "example")

    def test_unexpected_html_and_bad_id_still_fail(self):
        for html in ["<html>Not a profile</html>", page().replace("example:paper1", "wrong:paper1"), page(total="not-a-number")]:
            session = Mock()
            session.get.return_value = response(html)
            with self.assertRaises(ValueError):
                crawler.fetch_author(session, "example")
        session.get.return_value = response(status=404)
        with self.assertRaises(requests.HTTPError):
            crawler.fetch_author(session, "example")

    def test_repeated_page_still_fails(self):
        session = Mock()
        session.get.return_value = response(page(more=True))
        with self.assertRaisesRegex(ValueError, "pagination did not advance"):
            crawler.fetch_author(session, "example")

    def test_no_partial_publish_when_second_page_blocked(self):
        with tempfile.TemporaryDirectory() as directory, contextlib.chdir(directory):
            Path("results").mkdir()
            previous = {"updated": "2026-08-25", "citedby": 81}
            previous_text = json.dumps(previous)
            Path("results/gs_data.json").write_text(previous_text)
            Path("results/gs_data_shieldsio.json").write_text('{"message":"81"}')
            with patch.dict(os.environ, {"GOOGLE_SCHOLAR_ID": "example", "SERPAPI_API_KEY": "", "GITHUB_OUTPUT": "output.txt", "GITHUB_STEP_SUMMARY": "summary.md"}), patch.object(crawler.requests, "Session") as factory, contextlib.redirect_stdout(io.StringIO()):
                factory.return_value.__enter__.return_value.get.side_effect = [response(page(more=True)), response(status=429)]
                with self.assertRaises(SystemExit) as failure:
                    crawler.main()
                self.assertEqual(failure.exception.code, 1)
            self.assertEqual(Path("results/gs_data.json").read_text(), previous_text)
            self.assertEqual(Path("results/gs_data_shieldsio.json").read_text(), '{"message":"81"}')
            self.assertEqual(Path("output.txt").read_text(), "updated=false\n")
            self.assertIn("NOT updated", Path("summary.md").read_text())

    def test_success_writes_compatible_badge_and_data(self):
        with tempfile.TemporaryDirectory() as directory, contextlib.chdir(directory):
            with patch.dict(os.environ, {"GOOGLE_SCHOLAR_ID": "example", "SERPAPI_API_KEY": "", "GITHUB_OUTPUT": "output.txt", "GITHUB_STEP_SUMMARY": "summary.md"}), patch.object(crawler.requests, "Session") as factory, contextlib.redirect_stdout(io.StringIO()):
                factory.return_value.__enter__.return_value.get.return_value = response(page())
                crawler.main()
            author = json.loads(Path("results/gs_data.json").read_text())
            badge = json.loads(Path("results/gs_data_shieldsio.json").read_text())
            self.assertEqual(badge["message"], str(author["citedby"]))
            self.assertEqual(badge["schemaVersion"], 1)
            self.assertEqual(Path("output.txt").read_text(), "updated=true\n")

    def test_missing_secret_still_fails(self):
        with patch.dict(os.environ, {"GOOGLE_SCHOLAR_ID": ""}):
            with self.assertRaisesRegex(ValueError, "GOOGLE_SCHOLAR_ID"):
                crawler.main()


def api_profile():
    return {
        "author": {"name": " Example Author "},
        "cited_by": {"table": [
            {"citations": {"all": "1,001", "since_2021": "1\u202f000"}},
            {"h_index": {"all": 1, "since_2021": 1}},
            {"i10_index": {"all": 0, "since_2021": 0}},
        ]},
        "articles": [
            {"citation_id": "example:a", "title": " First ", "year": 2026,
             "cited_by": {"value": "12", "link": "https://scholar.google.com/scholar?cites=123"}},
            {"citation_id": "example:b", "title": "Second", "cited_by": {"value": None}},
        ],
    }


class CrawlerSourceTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(contextlib.chdir(self.enterContext(tempfile.TemporaryDirectory())))
        self.key = "fake-secret-12345"
        self.enterContext(patch.dict(os.environ, {
            "GOOGLE_SCHOLAR_ID": "example", "SERPAPI_API_KEY": self.key,
            "GITHUB_OUTPUT": "output.txt", "GITHUB_STEP_SUMMARY": "summary.md",
        }))
        self.factory = self.enterContext(patch.object(crawler.requests, "Session"))
        self.get = self.factory.return_value.__enter__.return_value.get
        self.stdout = self.enterContext(contextlib.redirect_stdout(io.StringIO()))
        self.profile = Path("results/gs_data.json")
        self.badge = Path("results/gs_data_shieldsio.json")
        self.profile.parent.mkdir()
        self.profile.write_text('{"updated":"previous"}')
        self.badge.write_text('{"message":"81"}')

    def assert_previous_files(self):
        self.assertEqual(self.profile.read_text(), '{"updated":"previous"}')
        self.assertEqual(self.badge.read_text(), '{"message":"81"}')

    def test_serpapi_complete_profile_and_publication_schema(self):
        self.get.return_value = response(json.dumps(api_profile()))
        crawler.main()
        author = json.loads(self.profile.read_text())
        self.assertEqual(datetime.fromisoformat(author.pop("updated")).utcoffset(), timedelta(0))
        self.assertEqual(author, {
            "scholar_id": "example", "name": "Example Author", "citedby": 1001, "citedby5y": 1000,
            "hindex": 1, "hindex5y": 1, "i10index": 0, "i10index5y": 0,
            "publications": {
                "example:a": {"author_pub_id": "example:a", "bib": {"title": "First", "pub_year": "2026"},
                              "num_citations": 12, "citedby_url": "https://scholar.google.com/scholar?cites=123"},
                "example:b": {"author_pub_id": "example:b", "bib": {"title": "Second", "pub_year": ""},
                              "num_citations": 0},
            },
        })
        self.assertEqual(json.loads(self.badge.read_text()), {"schemaVersion": 1, "label": "citations", "message": "1001"})

    def test_serpapi_pagination(self):
        first = api_profile()
        first["serpapi_pagination"] = {"next": "https://example.invalid/next"}
        second = {"articles": [{"citation_id": "example:c", "title": "Third"}]}
        self.get.side_effect = [response(json.dumps(first)), response(json.dumps(second))]
        crawler.main()
        self.assertEqual(set(json.loads(self.profile.read_text())["publications"]), {"example:a", "example:b", "example:c"})
        self.assertEqual(self.get.call_count, 2)
        for start, call in zip((0, 100), self.get.call_args_list):
            self.assertEqual(call.args, (crawler.SERPAPI_URL,))
            self.assertEqual(call.kwargs, {"params": {"engine": "google_scholar_author", "author_id": "example",
                             "hl": "en", "start": start, "num": 100, "api_key": self.key}, "timeout": (10, 30)})

    def test_serpapi_repeated_page_fails_without_partial_publish(self):
        payload = api_profile()
        payload["serpapi_pagination"] = {"next": "more"}
        self.get.return_value = response(json.dumps(payload))
        with self.assertRaisesRegex(ValueError, "pagination did not advance"):
            crawler.main()
        self.assert_previous_files()

    def assert_secret_hidden(self, error):
        diagnostic = "".join(traceback.format_exception(error)) + self.stdout.getvalue()
        for path in (Path("summary.md"), Path("output.txt")):
            if path.exists():
                diagnostic += path.read_text()
        self.assertNotIn(self.key, diagnostic)

    def test_serpapi_temporary_errors_preserve_existing_data(self):
        for failure in (response(status=429), response(status=503), requests.Timeout(self.key),
                        response(json.dumps({"error": "Your account has run out of searches. " + self.key}))):
            with self.subTest(failure=type(failure).__name__):
                Path("output.txt").write_text("")
                self.get.side_effect = [failure]
                try:
                    crawler.main()
                except SystemExit as error:
                    self.assertEqual(error.code, 1)
                    self.assertIsInstance(error.__cause__, crawler.ScholarUnavailable)
                    self.assert_secret_hidden(error)
                else:
                    self.fail("Expected a temporary fetch failure")
                self.assertEqual(Path("output.txt").read_text(), "updated=false\n")
                self.assert_previous_files()

    def test_serpapi_auth_error_and_secret_redaction(self):
        for failure, expected in [
            (response(status=401), "authentication failed"), (response(status=403), "authentication failed"),
            (response(json.dumps({"error": "Invalid key " + self.key})), "[REDACTED]"),
            (response(json.dumps({"search_metadata": {"status": self.key}})), "[REDACTED]"),
            (response(self.key), "invalid JSON"), (requests.TooManyRedirects(self.key), "request failed"),
        ]:
            with self.subTest(expected=expected):
                self.get.side_effect = [failure]
                try:
                    crawler.main()
                except ValueError as error:
                    self.assertIn(expected, str(error))
                    self.assert_secret_hidden(error)
                else:
                    self.fail("Expected an API error")
                self.assert_previous_files()

    def test_serpapi_malformed_payloads_fail(self):
        for path, value in [
            (("cited_by",), {}), (("cited_by", "table", 0, "citations"), {"all": 1}),
            (("cited_by", "table", 1, "h_index", "all"), True),
            (("articles", 0, "citation_id"), "another:a"), (("articles", 0, "cited_by", "value"), -1),
            (("articles",), None),
        ]:
            with self.subTest(path=path):
                payload = api_profile()
                target = payload
                for field in path[:-1]:
                    target = target[field]
                if value is None:
                    del target[path[-1]]
                else:
                    target[path[-1]] = value
                self.get.return_value = response(json.dumps(payload))
                with self.assertRaises(ValueError):
                    crawler.main()
                self.assert_previous_files()

    def test_main_uses_serpapi_when_key_present(self):
        self.get.return_value = response(json.dumps(api_profile()))
        crawler.main(["--output-dir", "custom"])
        self.assertEqual(self.get.call_args.args, (crawler.SERPAPI_URL,))
        self.assertTrue((Path("custom") / self.profile.name).is_file())
        self.assertTrue((Path("custom") / self.badge.name).is_file())
        self.assertEqual(Path("output.txt").read_text(), "updated=true\n")
        self.assert_previous_files()

    def test_main_direct_fallback_hints_serpapi_on_403(self):
        del os.environ["SERPAPI_API_KEY"]
        self.get.return_value = response(status=403)
        with self.assertRaises(SystemExit) as failure:
            crawler.main()
        self.assertEqual(failure.exception.code, 1)
        self.assertEqual(self.get.call_args.args, (crawler.SCHOLAR_URL,))
        self.assertIn("Configure SERPAPI_API_KEY", Path("summary.md").read_text())
        self.assertEqual(Path("output.txt").read_text(), "updated=false\n")
        self.assert_previous_files()

    def test_from_html_single_and_multi_page_and_incomplete_check(self):
        Path("first.html").write_text(page(more=True), encoding="utf-8")
        Path("last.html").write_text(page("paper2"), encoding="utf-8")
        os.environ["GOOGLE_SCHOLAR_ID"] = ""
        args = ["--scholar-id", "example", "--from-html"]
        with self.assertRaisesRegex(ValueError, "incomplete"):
            crawler.main([*args, "first.html"])
        self.assert_previous_files()
        crawler.main([*args, "last.html"])
        self.assertEqual(set(json.loads(self.profile.read_text())["publications"]), {"example:paper2"})
        crawler.main([*args, "first.html", "last.html"])
        self.assertEqual(set(json.loads(self.profile.read_text())["publications"]), {"example:paper1", "example:paper2"})
        self.factory.assert_not_called()


if __name__ == "__main__":
    unittest.main()
