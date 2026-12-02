"""Fetch public Scholar statistics; never publish an incomplete or blocked response."""

import argparse
import json
import os
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import parse_qs, urljoin, urlparse

import requests
from bs4 import BeautifulSoup

SCHOLAR_URL = "https://scholar.google.com/citations"
SERPAPI_URL = "https://serpapi.com/search.json"


class ScholarUnavailable(Exception):
    """A temporary network failure or an explicit Scholar access restriction."""


def fetch_page(session, scholar_id, start):
    try:
        response = session.get(
            SCHOLAR_URL,
            params={"user": scholar_id, "hl": "en", "cstart": start, "pagesize": 100},
            timeout=(10, 20),
        )
    except (requests.Timeout, requests.ConnectionError) as error:
        raise ScholarUnavailable("Google Scholar could not be reached.") from error
    if response.status_code in (403, 429) or response.status_code >= 500:
        raise ScholarUnavailable(f"Google Scholar returned HTTP {response.status_code}.")
    response.raise_for_status()
    soup = BeautifulSoup(response.text, "html.parser")
    if (
        "/sorry/" in response.url
        or "unusual traffic" in soup.get_text(" ", strip=True).lower()
        or soup.select_one("#captcha-form, .g-recaptcha")
    ):
        raise ScholarUnavailable("Google Scholar returned a traffic restriction page.")
    return soup


def number(text):
    # Empty citation cells represent zero citations.
    return int(text.replace(",", "").replace("\u202f", "").strip() or "0")


def parse_profile(soup, scholar_id):
    name = soup.select_one("#gsc_prf_in")
    stats = soup.select("#gsc_rsb_st .gsc_rsb_std")
    if name is None or not name.get_text(strip=True) or len(stats) != 6:
        raise ValueError("Scholar author name/statistics missing; check the profile ID or page markup.")
    author = {"scholar_id": scholar_id, "name": name.get_text(strip=True)}
    for key, cell in zip(
        ("citedby", "citedby5y", "hindex", "hindex5y", "i10index", "i10index5y"), stats
    ):
        if not cell.get_text(strip=True):
            raise ValueError("Scholar statistics are empty; refusing a partial update.")
        author[key] = number(cell.get_text())
    author["publications"] = {}
    return author


def parse_publications(soup, scholar_id):
    if soup.select_one("#gsc_a_b") is None:
        raise ValueError("Scholar publication table missing; refusing a partial update.")
    publications = {}
    for row in soup.select(".gsc_a_tr"):
        title = row.select_one(".gsc_a_at")
        citations = row.select_one(".gsc_a_ac")
        if title is None or citations is None:
            raise ValueError("Incomplete Scholar publication row.")
        query = parse_qs(urlparse(title.get("href", "")).query)
        pub_id = query.get("citation_for_view", [""])[0]
        if not pub_id.startswith(scholar_id + ":"):
            raise ValueError("Missing or unexpected Scholar publication ID.")
        year = row.select_one(".gsc_a_y")
        publication = {
            "author_pub_id": pub_id,
            "bib": {"title": title.get_text(strip=True), "pub_year": year.get_text(strip=True) if year else ""},
            "num_citations": number(citations.get_text()),
        }
        if citations.get("href"):
            publication["citedby_url"] = urljoin(SCHOLAR_URL, citations["href"])
        publications[pub_id] = publication
    return publications


def fetch_author(session, scholar_id):
    soup = fetch_page(session, scholar_id, 0)
    author = parse_profile(soup, scholar_id)
    for start in range(0, 1000, 100):
        if start:
            soup = fetch_page(session, scholar_id, start)
        publications = parse_publications(soup, scholar_id)
        if start and (not publications or author["publications"].keys() & publications.keys()):
            raise ValueError("Scholar pagination did not advance; refusing a partial update.")
        author["publications"].update(publications)
        more = soup.select_one("#gsc_bpf_more")
        if (more is not None and more.has_attr("disabled")) or (more is None and len(publications) < 100):
            break
    else:
        raise ValueError("Scholar pagination exceeded the limit; refusing a partial update.")
    author["updated"] = datetime.now(timezone.utc).isoformat()
    return author


def _parse_non_negative_int(value, field_name):
    if isinstance(value, str):
        try:
            value = int(value.strip().replace(",", "").replace("\u202f", ""))
        except ValueError:
            raise ValueError(f"Invalid integer for {field_name}.") from None
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f"Expected a non-negative integer for {field_name}.")
    return value


def _parse_optional_citations(value):
    if value is None or (isinstance(value, str) and not value.strip()):
        return 0
    return _parse_non_negative_int(value, "num_citations")


def fetch_serpapi_page(session, scholar_id, api_key, start):
    try:
        response = session.get(
            SERPAPI_URL,
            params={"engine": "google_scholar_author", "author_id": scholar_id,
                    "hl": "en", "start": start, "num": 100, "api_key": api_key},
            timeout=(10, 30),
        )
    except (requests.Timeout, requests.ConnectionError):
        raise ScholarUnavailable("SerpApi could not be reached.") from None
    except requests.RequestException:
        # Requests exceptions can include the authenticated URL.
        raise ValueError("SerpApi request failed.") from None
    status = response.status_code
    if status in (401, 403):
        raise ValueError(f"SerpApi authentication failed with HTTP {status}; check SERPAPI_API_KEY.")
    if status == 429 or status >= 500:
        raise ScholarUnavailable(f"SerpApi returned HTTP {status}.")
    if status != 200:
        raise ValueError(f"SerpApi returned unexpected HTTP {status}.")
    try:
        payload = response.json()
    except ValueError:
        raise ValueError("SerpApi returned invalid JSON.") from None
    if not isinstance(payload, dict):
        raise ValueError("Expected a SerpApi JSON object.")
    if payload.get("error"):
        message = str(payload["error"])
        if api_key:
            message = message.replace(api_key, "[REDACTED]")
        temporary_errors = ("rate limit", "too many requests", "run out of searches",
                            "temporarily unavailable", "timed out")
        if any(reason in message.lower() for reason in temporary_errors):
            raise ScholarUnavailable(f"SerpApi error: {message}")
        raise ValueError(f"SerpApi error: {message}")
    metadata = payload.get("search_metadata")
    if isinstance(metadata, dict) and "status" in metadata and metadata["status"] != "Success":
        status_text = str(metadata["status"])
        if api_key:
            status_text = status_text.replace(api_key, "[REDACTED]")
        raise ValueError(f"SerpApi search status was {status_text!r}.")
    return payload


def parse_serpapi_profile(payload, scholar_id):
    info = payload.get("author")
    name = info.get("name") if isinstance(info, dict) else None
    if not isinstance(name, str) or not name.strip():
        raise ValueError("SerpApi author name missing.")
    cited_by = payload.get("cited_by")
    table = cited_by.get("table") if isinstance(cited_by, dict) else None
    if not isinstance(table, list):
        raise ValueError("SerpApi citation table missing.")
    metrics = {}
    for row in table:
        if not isinstance(row, dict):
            raise ValueError("Invalid SerpApi citation table row.")
        metrics.update(row)
    author = {"scholar_id": scholar_id, "name": name.strip(), "publications": {}}
    for metric, key in (("citations", "citedby"), ("h_index", "hindex"), ("i10_index", "i10index")):
        entry = metrics.get(metric)
        if not isinstance(entry, dict):
            raise ValueError(f"SerpApi metric {metric} missing.")
        since = [field for field in entry if field.startswith("since_")]
        if len(since) != 1:
            raise ValueError(f"Expected one since_ field for {metric}.")
        author[key] = _parse_non_negative_int(entry.get("all"), metric)
        author[key + "5y"] = _parse_non_negative_int(entry[since[0]], metric)
    return author


def parse_serpapi_publications(payload, scholar_id):
    articles = payload.get("articles")
    if not isinstance(articles, list):
        raise ValueError("SerpApi articles list missing; refusing a partial update.")
    publications = {}
    for article in articles:
        if not isinstance(article, dict):
            raise ValueError("Invalid SerpApi article.")
        title = article.get("title")
        pub_id = article.get("citation_id")
        if not isinstance(title, str) or not title.strip():
            raise ValueError("Missing SerpApi article title.")
        if not isinstance(pub_id, str) or not pub_id.startswith(scholar_id + ":"):
            raise ValueError("Missing or unexpected Scholar publication ID.")
        year = article.get("year")
        citations = article.get("cited_by")
        if citations is None:
            citations = {}
        if not isinstance(citations, dict):
            raise ValueError("Invalid SerpApi article citation data.")
        publication = {
            "author_pub_id": pub_id,
            "bib": {"title": title.strip(), "pub_year": "" if year is None else str(year).strip()},
            "num_citations": _parse_optional_citations(citations.get("value")),
        }
        link = citations.get("link")
        if isinstance(link, str) and link.strip():
            publication["citedby_url"] = link.strip()
        publications[pub_id] = publication
    return publications


def fetch_author_serpapi(session, scholar_id, api_key):
    payload = fetch_serpapi_page(session, scholar_id, api_key, 0)
    author = parse_serpapi_profile(payload, scholar_id)
    for start in range(0, 1000, 100):
        if start:
            payload = fetch_serpapi_page(session, scholar_id, api_key, start)
        publications = parse_serpapi_publications(payload, scholar_id)
        if start and (not publications or author["publications"].keys() & publications.keys()):
            raise ValueError("Scholar pagination did not advance; refusing a partial update.")
        author["publications"].update(publications)
        pagination = payload.get("serpapi_pagination")
        if not (isinstance(pagination, dict) and pagination.get("next")):
            break
    else:
        raise ValueError("Scholar pagination exceeded the limit; refusing a partial update.")
    author["updated"] = datetime.now(timezone.utc).isoformat()
    return author


def fetch_author_from_html(html_paths, scholar_id):
    if not html_paths:
        raise ValueError("At least one saved Scholar HTML page is required.")
    for index, path in enumerate(html_paths):
        soup = BeautifulSoup(Path(path).read_text(encoding="utf-8"), "html.parser")
        if index == 0:
            author = parse_profile(soup, scholar_id)
        publications = parse_publications(soup, scholar_id)
        if index and (not publications or author["publications"].keys() & publications.keys()):
            raise ValueError("Scholar pagination did not advance; refusing a partial update.")
        author["publications"].update(publications)
    more = soup.select_one("#gsc_bpf_more")
    if more is not None and not more.has_attr("disabled"):
        raise ValueError("Saved Scholar HTML appears incomplete (more pages available); pass all paginated HTML files.")
    author["updated"] = datetime.now(timezone.utc).isoformat()
    return author


def report(updated, message):
    print(message, flush=True)
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as output:
            output.write(f"updated={str(updated).lower()}\n")
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as summary:
            summary.write(message + "\n")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scholar-id", default=os.environ.get("GOOGLE_SCHOLAR_ID", "").strip())
    parser.add_argument("--from-html", nargs="+", metavar="PATH")
    parser.add_argument("--output-dir", default="results")
    args = parser.parse_args(argv if argv is not None else [])
    scholar_id = args.scholar_id.strip()
    if not scholar_id:
        raise ValueError("GOOGLE_SCHOLAR_ID is required.")
    serpapi_key = os.environ.get("SERPAPI_API_KEY", "").strip()
    try:
        if args.from_html:
            author = fetch_author_from_html(args.from_html, scholar_id)
        else:
            with requests.Session() as session:
                if serpapi_key:
                    author = fetch_author_serpapi(session, scholar_id, serpapi_key)
                else:
                    author = fetch_author(session, scholar_id)
    except ScholarUnavailable as error:
        hint = "Retry on the next scheduled run."
        if not serpapi_key and not args.from_html:
            hint = "Configure SERPAPI_API_KEY (recommended for GitHub Actions) or retry on the next scheduled run."
        report(False, f"::error::Citation data NOT updated: {error} Previous data and its timestamp are unchanged. {hint}")
        raise SystemExit(1) from error
    # Both files are produced only after every page was fetched and validated.
    results = Path(args.output_dir)
    results.mkdir(parents=True, exist_ok=True)
    badge = {"schemaVersion": 1, "label": "citations", "message": str(author["citedby"])}
    profile_path = results / "gs_data.json"
    badge_path = results / "gs_data_shieldsio.json"
    with TemporaryDirectory(dir=results) as directory:
        stage = Path(directory)
        (stage / "profile").write_text(json.dumps(author, ensure_ascii=False, indent=2), encoding="utf-8")
        (stage / "badge").write_text(json.dumps(badge), encoding="utf-8")
        backup = stage / "previous"
        if profile_path.exists():
            shutil.copy2(profile_path, backup)
        (stage / "profile").replace(profile_path)
        try:
            (stage / "badge").replace(badge_path)
        except OSError:
            if backup.exists():
                backup.replace(profile_path)
            else:
                profile_path.unlink()
            raise
    report(True, f"Fetched {author['citedby']} citations and {len(author['publications'])} publications at {author['updated']}. Ready to publish.")


if __name__ == "__main__":
    main(sys.argv[1:])
