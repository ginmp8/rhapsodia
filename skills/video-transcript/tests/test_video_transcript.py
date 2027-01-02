import contextlib
import hashlib
import importlib.util
import io
import json
import sys
import tempfile
import types
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

TOOL = Path(__file__).resolve().parents[1] / "scripts/video_transcript.py"
spec = importlib.util.spec_from_file_location("video_transcript", TOOL)
vt = importlib.util.module_from_spec(spec)
spec.loader.exec_module(vt)

VIDEO_ID = "abcdefghijk"
CHAPTER_COUNT = 8


class Captions(list):
    video_id = VIDEO_ID
    language_code = "en"
    language = "English"
    is_generated = True


def metadata_fixture():
    return {"schemaVersion": 1, "videoId": VIDEO_ID, "title": "A / Video: Title?!", "author": "Example",
            "source": "youtube-oembed", "retrievedAt": "2026-01-01T00:00:00+00:00"}


def archive_record(**overrides):
    record = {
        "schemaVersion": 1,
        "videoId": VIDEO_ID,
        "source": f"https://www.youtube.com/watch?v={VIDEO_ID}",
        "language": "English",
        "languageCode": "en",
        "isGenerated": False,
        "retrievedAt": "2025-02-03T04:05:06+00:00",
        "complete": False,
        "completeness": "partial",
        "snippets": [{"start": 1.0, "duration": 2.0, "text": "Synthetic public caption."}],
    }
    record.update(overrides)
    return record


def fixture():
    return Captions([
        SimpleNamespace(start=1.25, duration=2.0, text="See github.com/example/widget."),
        SimpleNamespace(start=5.0, duration=.1, text="Hello\nworld and https://github.com/Example/Widget.git"),
        SimpleNamespace(start=8.0, duration=1.0, text="A spoken project name is not a verified URL."),
    ])


def fake_fetch_modules(response_factory, seen):
    class FakeCookies:
        def set(self, name, value, **kwargs):
            seen["cookie_calls"].append((name, value, kwargs))

    class FakeSession:
        def __init__(self):
            self.trust_env = True
            self.cookies = FakeCookies()

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def get(self, url, **kwargs):
            kwargs.setdefault("allow_redirects", True)
            return self.request("GET", url, **kwargs)

        def request(self, method, url, **kwargs):
            seen["requests"].append((method, url, dict(kwargs)))
            return response_factory()

    class FakeTranscript:
        video_id = VIDEO_ID
        language_code = "en"
        language = "English"
        is_generated = True

        def fetch(self):
            seen["fetches"] += 1
            return fixture()

    class FakeYouTubeTranscriptApi:
        def __init__(self, http_client=None):
            self.http_client = http_client

        def list(self, video_id):
            url = f"https://www.youtube.com/watch?v={video_id}"
            response = self.http_client.get(url)
            if "consent.youtube.com" in response.text.casefold():
                self.http_client.cookies.set("CONSENT", "YES+cb")
                response = self.http_client.get(url)
            return [FakeTranscript()]

    requests_module = types.ModuleType("requests")
    requests_module.Session = FakeSession
    youtube_module = types.ModuleType("youtube_transcript_api")
    youtube_module.YouTubeTranscriptApi = FakeYouTubeTranscriptApi
    return {"requests": requests_module, "youtube_transcript_api": youtube_module}


def cue_markup(timestamp, text):
    return (f'<ytd-transcript-segment-renderer><div class="segment-timestamp">{timestamp}</div>'
            f'<div class="segment-text">{text}</div></ytd-transcript-segment-renderer>')


def panel_markup(cues, *, nested_header=True, chapters=False, header=None, body_extra="",
                 after_panel="", before_panel=""):
    if header is None:
        if nested_header:
            header = ('<header><h2>Transcript</h2><form>'
                      '<input type="search" placeholder="Search transcript"></form></header>')
        else:
            header = '<h2>Transcript</h2><form><input type="search"></form>'
    if chapters:
        body = "".join(
            f'<section class="chapter" data-chapter="{index}"><h3>Chapter {index}</h3>'
            f'{cue_markup(timestamp, text)}</section>'
            for index, (timestamp, text) in enumerate(cues, 1))
    else:
        body = "".join(cue_markup(timestamp, text) for timestamp, text in cues)
    return (f'<!DOCTYPE html><html><body>{before_panel}<section id="transcript-panel">{header}'
            f'<div id="segments-container">{body}{body_extra}</div></section>{after_panel}</body></html>')


class VideoTranscriptTests(unittest.TestCase):
    def test_url_variants(self):
        for value in (VIDEO_ID, f"https://youtube.com/watch?v={VIDEO_ID}&t=20",
                      f"https://youtu.be/{VIDEO_ID}", f"https://www.youtube.com/shorts/{VIDEO_ID}",
                      f"https://m.youtube.com/live/{VIDEO_ID}"):
            self.assertEqual(vt.video_id_from(value), VIDEO_ID)

    def test_invalid_url(self):
        for value in ("https://youtube.com.evil.example/watch?v=abcdefghijk",
                      "https://user@youtube.com/watch?v=abcdefghijk",
                      "http://youtube.com/watch?v=abcdefghijk",
                      "https://youtube.com:444/watch?v=abcdefghijk",
                      "https://youtube.com/watch?v=abcdefghijk&v=ABCDEFGHIJK",
                      "../not-a-video"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                vt.video_id_from(value)

    def test_title_index_is_a_single_noncopying_alias(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            directory, record = vt.save_captions(root, VIDEO_ID, fixture())
            with patch.object(vt, "fetch_video_metadata", return_value=metadata_fixture()) as fetch:
                vt.ensure_metadata(root, VIDEO_ID)
                vt.ensure_metadata(root, VIDEO_ID)
                self.assertEqual(fetch.call_count, 1)
            alias = root / "by-title" / ("a-video-title--" + VIDEO_ID)
            self.assertTrue(alias.is_symlink())
            self.assertEqual(alias.resolve(), (root / VIDEO_ID).resolve())
            self.assertEqual(vt.summary(directory, record)["title"], "A / Video: Title?!")
            self.assertEqual(len(list(vt.records(root))), 1)
            output = io.StringIO()
            with redirect_stdout(output):
                self.assertEqual(vt.main(["--store", tmp, "search", "video: title", "--title"]), 0)
            self.assertEqual(len(json.loads(output.getvalue())["matches"]), 1)

    def test_metadata_failure_preserves_caption_archive(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(vt, "fetch_captions", return_value=fixture()), patch.object(vt, "fetch_video_metadata", side_effect=RuntimeError("unavailable")):
            out, err = io.StringIO(), io.StringIO()
            with redirect_stdout(out), redirect_stderr(err):
                self.assertEqual(vt.main(["--store", tmp, "fetch", VIDEO_ID]), 0)
            self.assertIsNone(json.loads(out.getvalue())["title"])
            self.assertIn("Captions preserved", err.getvalue())
            self.assertEqual(len(list(vt.records(Path(tmp)))), 1)

    def test_timestamp(self):
        self.assertEqual(vt.clock(3661.234), "01:01:01.234")
        self.assertEqual(vt.clock(1.25, True), "00:00:01,250")

    def test_archive_and_cache(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with patch.object(vt, "fetch_captions", return_value=fixture()) as fetch, patch.object(vt, "fetch_video_metadata", return_value=metadata_fixture()):
                for expected in ("saved", "cached"):
                    stdout = io.StringIO()
                    with redirect_stdout(stdout):
                        self.assertEqual(vt.main(["--store", tmp, "fetch", VIDEO_ID]), 0)
                    self.assertEqual(json.loads(stdout.getvalue())["status"], expected)
                self.assertEqual(fetch.call_count, 1)
            target = root / VIDEO_ID / "en"
            self.assertIn("00:00:01.250", (target / "transcript.md").read_text())
            self.assertIn("00:00:05,000 --> 00:00:05,200", (target / "transcript.srt").read_text())
            record = vt.read_record(target / "captions.json")
            self.assertEqual(len(record["snippets"]), 3)
            self.assertFalse(record["complete"])
            self.assertEqual(record["completeness"], "unknown")
            self.assertEqual(list(root.glob("*/*/captions.json")), [target / "captions.json"])
            self.assertFalse(list(root.rglob(".pending-*")))

    def test_search_and_references(self):
        with tempfile.TemporaryDirectory() as tmp:
            _, record = vt.save_captions(Path(tmp), VIDEO_ID, fixture())
            self.assertEqual(vt.extract_refs(record), [{
                "repository": "example/widget", "url": "https://github.com/example/widget",
                "timestamp": "00:00:01.250", "verified": False}])
            out = io.StringIO()
            with redirect_stdout(out):
                self.assertEqual(vt.main(["--store", tmp, "search", "HELLO"]), 0)
            self.assertEqual(len(json.loads(out.getvalue())["matches"]), 1)
            out = io.StringIO()
            with redirect_stdout(out):
                self.assertEqual(vt.main(["--store", tmp, "list"]), 0)
            self.assertEqual(json.loads(out.getvalue())["videos"][0]["videoId"], VIDEO_ID)

    def test_invalid_response_and_empty_fail_without_archive(self):
        with tempfile.TemporaryDirectory() as tmp:
            for data in (Captions(), Captions([SimpleNamespace(start=float("nan"), duration=1, text="bad")])):
                with self.assertRaises(ValueError):
                    vt.save_captions(Path(tmp), VIDEO_ID, data)
            with self.assertRaises(ValueError):
                vt.save_captions(Path(tmp), "ABCDEFGHIJK", fixture())
            self.assertEqual(list(Path(tmp).iterdir()), [])

    def test_archive_refuses_symlink_directory(self):
        with tempfile.TemporaryDirectory() as tmp, tempfile.TemporaryDirectory() as outside:
            root = Path(tmp)
            (root / VIDEO_ID).symlink_to(outside, target_is_directory=True)
            with self.assertRaises(ValueError):
                vt.save_captions(root, VIDEO_ID, fixture())
            self.assertEqual(list(Path(outside).iterdir()), [])

    def test_failed_request_is_not_reported_as_success(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(vt, "fetch_captions", side_effect=RuntimeError("no captions")):
            err, out = io.StringIO(), io.StringIO()
            with redirect_stderr(err), redirect_stdout(out):
                self.assertEqual(vt.main(["--store", tmp, "fetch", VIDEO_ID]), 1)
            self.assertIn("no captions", err.getvalue())
            self.assertEqual(out.getvalue(), "")
            self.assertEqual(list(Path(tmp).glob("*/*/captions.json")), [])

    def test_concurrent_fetches_reuse_one_result(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(vt, "fetch_captions", return_value=fixture()) as fetch:
            with ThreadPoolExecutor(max_workers=2) as pool:
                results = list(pool.map(lambda _: vt.fetch_archive(Path(tmp), VIDEO_ID, ("en",), False), range(2)))
            self.assertEqual(sorted(item[0] for item in results), ["cached", "saved"])
            self.assertEqual(fetch.call_count, 1)
            self.assertEqual(len(list(Path(tmp).glob("*/*/captions.json"))), 1)

    def test_panel_parser_valid_eight_chapters_and_escaped_quotes(self):
        cues = [
            ("0:00", "He said &quot;hello&quot; and &#39;goodbye&#39;."),
            ("0:15", "Chapter two &amp; onward."),
            ("0:30", "Third chapter."),
            ("0:45", "Fourth chapter."),
            ("1:00", "Fifth chapter."),
            ("1:15", "Sixth chapter."),
            ("1:30", "Seventh chapter."),
            ("1:45", "Eighth chapter."),
        ]
        parsed = vt.parse_transcript_panel(panel_markup(cues, chapters=True))
        self.assertEqual(len(parsed["snippets"]), CHAPTER_COUNT)
        self.assertEqual(len(parsed["chapters"]), CHAPTER_COUNT)
        self.assertEqual(parsed["chapters"][0]["title"], "Chapter 1")
        self.assertEqual(parsed["chapters"][-1]["start"], 105.0)
        self.assertEqual(parsed["snippets"][0]["text"], 'He said "hello" and \'goodbye\'.')
        self.assertEqual(parsed["snippets"][0]["start"], 0.0)
        self.assertEqual(parsed["snippets"][0]["duration"], 15.0)
        self.assertFalse(parsed["complete"])
        self.assertEqual(parsed["completeness"], "unknown")

    def test_panel_import_no_live_calls_cache_provenance_and_title_alias(self):
        cues = [(f"{index}:00", f'Synthetic chapter {index} says &quot;ok&quot;.') for index in range(CHAPTER_COUNT)]
        html = panel_markup(cues, chapters=True).replace(
            '<section id="transcript-panel">',
            '<section id="transcript-panel" data-retrieved-at="2026-02-03T04:05:06+00:00">')
        with tempfile.TemporaryDirectory() as tmp, \
                patch.object(vt, "fetch_captions", side_effect=AssertionError("live fetch forbidden")), \
                patch.object(vt, "fetch_video_metadata", side_effect=AssertionError("live metadata forbidden")):
            root = Path(tmp)
            status, directory, record = vt.import_panel(
                root, VIDEO_ID, html, title="Public / Talk: Title?!", author="Example Channel")
            self.assertEqual(status, "saved")
            self.assertEqual(record["retrievedAt"], "2026-02-03T04:05:06+00:00")
            self.assertEqual(record["source"], f"https://www.youtube.com/watch?v={VIDEO_ID}")
            self.assertEqual(record["provenance"]["kind"], "official-transcript-panel-html")
            self.assertEqual(record["provenance"]["sha256"], hashlib.sha256(html.encode("utf-8")).hexdigest())
            self.assertFalse(record["complete"])
            self.assertEqual(record["completeness"], "unknown")
            self.assertEqual(len(record["chapters"]), CHAPTER_COUNT)
            self.assertEqual(len(record["snippets"]), CHAPTER_COUNT)
            self.assertEqual(record["snippets"][0]["text"], 'Synthetic chapter 0 says "ok".')
            alias = root / "by-title" / ("public-talk-title--" + VIDEO_ID)
            self.assertTrue(alias.is_symlink())
            self.assertEqual(alias.resolve(), (root / VIDEO_ID).resolve())
            status2, directory2, record2 = vt.import_panel(root, VIDEO_ID, html, title="Different Title")
            self.assertEqual(status2, "cached")
            self.assertEqual(directory2, directory)
            self.assertEqual(len(record2["snippets"]), CHAPTER_COUNT)
            self.assertEqual(len(list(vt.records(root))), 1)
            self.assertFalse(list(root.rglob(".pending-*")))

    def test_archive_import_preserves_metadata_eight_chapters_and_cache(self):
        source_record = {
            "schemaVersion": 1,
            "videoId": VIDEO_ID,
            "source": f"https://www.youtube.com/watch?v={VIDEO_ID}",
            "language": "English",
            "languageCode": "en",
            "isGenerated": False,
            "retrievedAt": "2025-02-03T04:05:06+00:00",
            "title": "Seed / Public: Talk?!",
            "author": "Public Channel",
            "complete": False,
            "completeness": "partial",
            "provenance": {"kind": "seeded-public-archive", "reference": "public-example"},
            "chapters": [{"title": f"Chapter {index}", "start": float(index)} for index in range(CHAPTER_COUNT)],
            "snippets": [
                {"start": 1.25, "duration": 2.0, "text": 'He said "hello" without private data.'},
                {"start": 5.0, "duration": 1.0, "text": "Synthetic archive segment."},
            ],
        }
        with tempfile.TemporaryDirectory() as tmp, \
                patch.object(vt, "fetch_captions", side_effect=AssertionError("live fetch forbidden")), \
                patch.object(vt, "fetch_video_metadata", side_effect=AssertionError("live metadata forbidden")):
            root = Path(tmp)
            source_path = root / "seed-captions.json"
            source_path.write_text(json.dumps(source_record), encoding="utf-8")
            status, directory, record = vt.import_archive(root, source_path)
            self.assertEqual(status, "saved")
            self.assertEqual(record["retrievedAt"], source_record["retrievedAt"])
            self.assertEqual(record["provenance"], source_record["provenance"])
            self.assertEqual(record["completeness"], "partial")
            self.assertFalse(record["complete"])
            self.assertEqual(len(record["chapters"]), CHAPTER_COUNT)
            self.assertEqual(record["chapters"][-1]["title"], "Chapter 7")
            status2, _, record2 = vt.import_archive(root, source_path)
            self.assertEqual(status2, "cached")
            self.assertEqual(record2["retrievedAt"], source_record["retrievedAt"])
            self.assertEqual(len(list(vt.records(root))), 1)
            alias = root / "by-title" / ("seed-public-talk--" + VIDEO_ID)
            self.assertTrue(alias.is_symlink())
            self.assertEqual(alias.resolve(), (root / VIDEO_ID).resolve())
            self.assertFalse(list(root.rglob(".pending-*")))

    def test_cli_import_html_is_local_and_cached(self):
        html = panel_markup([("0:00", "Local &quot;panel&quot; import.")])
        with tempfile.TemporaryDirectory() as tmp, \
                patch.object(vt, "fetch_captions", side_effect=AssertionError("live fetch forbidden")), \
                patch.object(vt, "fetch_video_metadata", side_effect=AssertionError("live metadata forbidden")):
            root = Path(tmp)
            source = root / "panel.html"
            source.write_text(html, encoding="utf-8")
            for expected in ("saved", "cached"):
                output = io.StringIO()
                with redirect_stdout(output):
                    self.assertEqual(vt.main(["--store", tmp, "import", str(source), "--video", VIDEO_ID,
                                              "--title", "Local Panel"]), 0)
                self.assertEqual(json.loads(output.getvalue())["status"], expected)
            self.assertEqual(len(list(vt.records(root))), 1)
            self.assertEqual(vt.read_record(root / VIDEO_ID / "en" / "captions.json")["snippets"][0]["text"],
                             'Local "panel" import.')

    def test_panel_parser_rejects_structurally_invalid_markup(self):
        valid_cues = [("0:00", "First cue."), ("0:05", "Second cue.")]
        valid = panel_markup(valid_cues)
        cases = {
            "missing panel": "<html><body><p>No Transcript panel.</p></body></html>",
            "duplicate panel": valid + '<section id="transcript-panel"></section>',
            "missing nested header form": panel_markup(
                valid_cues, header='<header><h2>Transcript</h2></header>'),
            "duplicate forms": panel_markup(
                valid_cues, header='<header><h2>Transcript</h2><form><input type="search"></form>'
                                   '<form><textarea></textarea></form></header>'),
            "form not immediate in header": panel_markup(
                valid_cues, header='<header><h2>Transcript</h2><div><form>'
                                   '<input type="search"></form></div></header>'),
            "standalone textbox": panel_markup(
                valid_cues, header='<h2>Transcript</h2>'
            ).replace('<div id="segments-container">', '<input type="search"><div id="segments-container">'),
            "missing cue body": ('<section id="transcript-panel"><header><h2>Transcript</h2>'
                                 '<form><input type="search"></form></header></section>'),
            "duplicate cue body": valid.replace(
                '<div id="segments-container">',
                '<div id="segments-container"></div><div id="transcript-body">'),
            "recommendations inside panel": panel_markup(
                valid_cues, body_extra='<div class="recommendations">Unrelated</div>'),
            "recommendations sibling": panel_markup(
                valid_cues, after_panel='<aside aria-label="Recommendations">Unrelated</aside>'),
            "orphan panel text": valid.replace('<div id="segments-container">',
                                               '0:01 orphan text<div id="segments-container">'),
            "orphan heading text": valid.replace("<h2>Transcript</h2>", "<h2>Transcript 0:01</h2>"),
            "orphan control text": panel_markup(
                valid_cues, header='<header><h2>Transcript</h2><form><input type="search">'
                                   '<button>0:01 orphan</button></form></header>'),
            "duplicate timestamp": panel_markup([("0:00", "One."), ("0:00", "Two.")]),
            "malformed timestamp": panel_markup([("0:99", "Bad time.")]),
            "missing timestamp": panel_markup([("", "No time.")]),
            "truncated cue text": panel_markup([("0:00", "")]),
            "truncated html": valid[:-12],
            "truncated opening tag": valid + "<div",
        }
        for name, source in cases.items():
            with self.subTest(case=name), self.assertRaises(ValueError):
                vt.parse_transcript_panel(source)

    def test_panel_parser_accepts_flat_panel_and_embedded_timestamp(self):
        source = ('<section id="transcript-panel"><h2>Transcript</h2><form><input type="search"></form>'
                  '<div id="transcript-body">'
                  '<div class="cue">0:01 Embedded timestamp text.</div>'
                  '<div class="cue" data-start="0:05" data-text="Attribute &quot;timestamp&quot; text."></div>'
                  '</div></section>')
        parsed = vt.parse_transcript_panel(source)
        self.assertEqual(parsed["snippets"][0]["text"], "Embedded timestamp text.")
        self.assertEqual(parsed["snippets"][1]["text"], 'Attribute "timestamp" text.')
        self.assertEqual(parsed["snippets"][1]["start"], 5.0)

    def test_panel_parser_rejects_duplicate_timestamp_variants_and_malformed_cue(self):
        bad_sources = [
            panel_markup([("00:01", "One."), ("0:01", "Two.")]),
            panel_markup([("0:05", "Later."), ("0:01", "Earlier.")]),
            panel_markup([("0:01", "One.")]).replace(
                'class="segment-timestamp">0:01</div>', 'class="segment-timestamp">00:01</div>'
            ).replace('class="segment-text">One.', 'class="segment-text">0:01 Duplicate.'),
        ]
        for source in bad_sources:
            with self.subTest(), self.assertRaises(ValueError):
                vt.parse_transcript_panel(source)

    def test_panel_parser_rejects_hidden_panel_and_hidden_cue_text(self):
        valid = panel_markup([("0:00", "Visible cue.")])
        cases = {
            "hidden panel attribute": valid.replace(
                '<section id="transcript-panel">', '<section id="transcript-panel" hidden>'),
            "hidden panel style": valid.replace(
                '<section id="transcript-panel">',
                '<section id="transcript-panel" style="display: none !important">'),
            "aria-hidden panel": valid.replace(
                '<section id="transcript-panel">',
                '<section id="transcript-panel" aria-hidden="true">'),
            "hidden ancestor": valid.replace("<body>", "<body><div hidden>").replace("</body>", "</div></body>"),
            "hidden cue text attribute": valid.replace(
                'class="segment-text">Visible cue.', 'class="segment-text" hidden>Visible cue.'),
            "hidden cue text style": valid.replace(
                'class="segment-text">Visible cue.', 'class="segment-text" style="visibility:hidden">Visible cue.'),
            "aria-hidden cue timestamp": valid.replace(
                'class="segment-timestamp">0:00', 'class="segment-timestamp" aria-hidden="true">0:00'),
        }
        for name, source in cases.items():
            with self.subTest(case=name), self.assertRaises(ValueError):
                vt.parse_transcript_panel(source)

    def test_panel_parser_rejects_important_whitespace_hidden_and_closed_details(self):
        valid = panel_markup([("0:00", "Visible cue.")])
        cases = {
            "hidden cue container spaced important": valid.replace(
                "<ytd-transcript-segment-renderer>",
                '<ytd-transcript-segment-renderer style="display:none ! important">'),
            "hidden cue text spaced important": valid.replace(
                'class="segment-text">Visible cue.',
                'class="segment-text" style="display:none ! important">Visible cue.'),
            "hidden cue text mixed case comment": valid.replace(
                'class="segment-text">Visible cue.',
                'class="segment-text" style="DISPLAY: NONE ! /* normal */ IMPORTANT">Visible cue.'),
            "panel in closed details": valid.replace(
                "<body>", "<body><details><summary>Transcript</summary>").replace(
                "</body>", "</details></body>"),
            "collapsed details inside panel": valid.replace(
                '<div id="segments-container">',
                '<details><summary>More</summary><div id="segments-container">').replace(
                "</div></section>", "</div></details></section>"),
        }
        for name, source in cases.items():
            with self.subTest(case=name), self.assertRaises(ValueError):
                vt.parse_transcript_panel(source)
        open_details = valid.replace(
            "<body>", "<body><details open><summary>Transcript</summary>").replace(
            "</body>", "</details></body>")
        parsed = vt.parse_transcript_panel(open_details)
        self.assertEqual(parsed["snippets"][0]["text"], "Visible cue.")

    def test_panel_parser_rejects_password_and_aria_only_orphan_textbox(self):
        valid = panel_markup([("0:00", "Visible cue.")])
        cases = {
            "password input": valid.replace(
                '<input type="search" placeholder="Search transcript">', '<input type="password">'),
            "aria textbox orphan in header": valid.replace(
                "</form></header>", '</form><div role="textbox" aria-label="Extra"></div></header>'),
            "aria textbox orphan in panel": valid.replace(
                '<div id="segments-container">',
                '<span role="textbox" aria-label="Extra"></span><div id="segments-container">'),
        }
        for name, source in cases.items():
            with self.subTest(case=name), self.assertRaises(ValueError):
                vt.parse_transcript_panel(source)

    def test_panel_parser_rejects_missing_structure_duplicate_headings_and_orphan_buttons(self):
        cues = [("0:00", "One."), ("0:05", "Two.")]
        cases = {
            "missing header and form": panel_markup(cues, header=""),
            "missing form": panel_markup(cues, header="<header><h2>Transcript</h2></header>"),
            "flat missing form": panel_markup(cues, nested_header=False, header="<h2>Transcript</h2>"),
            "duplicate headings": panel_markup(
                cues, header='<header><h2>Transcript</h2><h2>Transcript</h2>'
                             '<form><input type="search"></form></header>'),
            "orphan search button in header": panel_markup(
                cues, header='<header><h2>Transcript</h2><form><input type="search"></form>'
                             '<button>Search</button></header>'),
            "orphan aria button in header": panel_markup(
                cues, header='<header><h2>Transcript</h2><form><input type="search"></form>'
                             '<button aria-label="Extra"></button></header>'),
            "unnamed button in header": panel_markup(
                cues, header='<header><h2>Transcript</h2><form><input type="search"></form>'
                             '<button></button></header>'),
        }
        for name, source in cases.items():
            with self.subTest(case=name), self.assertRaises(ValueError):
                vt.parse_transcript_panel(source)

    def test_panel_import_rejects_conflicting_declared_video_id(self):
        declared = "zyxwvutsrqp"
        html = panel_markup([("0:00", "Visible cue.")]).replace(
            '<section id="transcript-panel">',
            f'<section id="transcript-panel" data-video-id="{declared}">')
        with tempfile.TemporaryDirectory() as tmp, \
                patch.object(vt, "fetch_captions", side_effect=AssertionError("live fetch forbidden")), \
                patch.object(vt, "fetch_video_metadata", side_effect=AssertionError("live metadata forbidden")):
            root = Path(tmp)
            with self.assertRaises(ValueError):
                vt.import_panel(root, VIDEO_ID, html)
            self.assertEqual(list(root.iterdir()), [])

    def test_archive_import_rejects_invalid_timestamp_source_and_completeness(self):
        mutations = {
            "invalid retrievedAt": {"retrievedAt": "not-a-timestamp"},
            "unparseable retrievedAt": {"retrievedAt": "2025-99-99T00:00:00Z"},
            "unrelated source": {"source": "https://example.com/watch?v=" + VIDEO_ID},
            "source other video": {"source": "https://www.youtube.com/watch?v=ABCDEFGHIJK"},
            "contradictory not complete": {"complete": False, "completeness": "complete"},
            "contradictory complete partial": {"complete": True, "completeness": "partial"},
            "contradictory complete flags": {"complete": True, "isComplete": False},
        }
        for name, changes in mutations.items():
            with self.subTest(case=name), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                source = root / "captions.json"
                source.write_text(json.dumps(archive_record(**changes)), encoding="utf-8")
                with self.assertRaises(ValueError):
                    vt.import_archive(root / "store", source)
                self.assertEqual(list((root / "store").glob("*/*/captions.json")), [])

    def test_archive_import_rejects_non_string_completeness_without_archive_mutation(self):
        for name, completeness in (("list", []), ("object", {})):
            with self.subTest(completeness=name), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                store = root / "store"
                source = root / "captions.json"
                original = json.dumps(
                    archive_record(completeness=completeness), ensure_ascii=False) + "\n"
                source.write_text(original, encoding="utf-8")
                with self.assertRaises(ValueError):
                    vt.import_archive(store, source)
                self.assertEqual(source.read_text(encoding="utf-8"), original)
                self.assertFalse(store.exists())
                out, err = io.StringIO(), io.StringIO()
                with redirect_stdout(out), redirect_stderr(err):
                    self.assertEqual(vt.main(["--store", str(store), "import", str(source)]), 1)
                self.assertEqual(out.getvalue(), "")
                self.assertIn("ValueError", err.getvalue())
                self.assertNotIn("TypeError", err.getvalue())
                self.assertEqual(source.read_text(encoding="utf-8"), original)
                self.assertFalse(store.exists())

    def test_same_cache_key_rejects_different_archive_and_panel_content(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            store = root / "store"
            source = root / "captions.json"
            source.write_text(json.dumps(archive_record()), encoding="utf-8")
            self.assertEqual(vt.import_archive(store, source)[0], "saved")
            changed = archive_record(snippets=[{"start": 1.0, "duration": 2.0, "text": "Different caption."}])
            source.write_text(json.dumps(changed), encoding="utf-8")
            with self.assertRaises(ValueError):
                vt.import_archive(store, source)
            record = vt.read_record(store / VIDEO_ID / "en" / "captions.json")
            self.assertEqual(record["snippets"][0]["text"], "Synthetic public caption.")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            first = panel_markup([("0:00", "First local caption.")])
            second = panel_markup([("0:00", "Different local caption.")])
            self.assertEqual(vt.import_panel(root, VIDEO_ID, first)[0], "saved")
            with self.assertRaises(ValueError):
                vt.import_panel(root, VIDEO_ID, second)
            record = vt.read_record(root / VIDEO_ID / "en" / "captions.json")
            self.assertEqual(record["snippets"][0]["text"], "First local caption.")

    def test_cached_fetch_is_fully_offline_without_metadata_request(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            vt.save_captions(root, VIDEO_ID, fixture())
            with patch.object(vt, "fetch_captions", side_effect=AssertionError("live captions forbidden")), \
                    patch.object(vt, "fetch_video_metadata", side_effect=AssertionError("live metadata forbidden")):
                out, err = io.StringIO(), io.StringIO()
                with redirect_stdout(out), redirect_stderr(err):
                    self.assertEqual(vt.main(["--store", tmp, "fetch", VIDEO_ID]), 0)
                payload = json.loads(out.getvalue())
                self.assertEqual(payload["status"], "cached")
                self.assertIsNone(payload["title"])
                self.assertEqual(err.getvalue(), "")

    def test_restriction_stops_nonzero_without_metadata_retry(self):
        with tempfile.TemporaryDirectory() as tmp, \
                patch.object(vt, "fetch_captions", return_value=fixture()) as captions, \
                patch.object(vt, "fetch_video_metadata",
                             side_effect=RuntimeError("403 access restricted")) as metadata:
            out, err = io.StringIO(), io.StringIO()
            with redirect_stdout(out), redirect_stderr(err):
                self.assertEqual(vt.main(["--store", tmp, "fetch", VIDEO_ID]), 1)
            self.assertEqual(captions.call_count, 1)
            self.assertEqual(metadata.call_count, 1)
            self.assertEqual(out.getvalue(), "")
            self.assertIn("restricted", err.getvalue().casefold())
            self.assertEqual(len(list(vt.records(Path(tmp)))), 1)
        with tempfile.TemporaryDirectory() as tmp, \
                patch.object(vt, "fetch_captions", side_effect=RuntimeError("403 Forbidden")) as captions, \
                patch.object(vt, "fetch_video_metadata",
                             side_effect=AssertionError("metadata access after restriction")) as metadata:
            out, err = io.StringIO(), io.StringIO()
            with redirect_stdout(out), redirect_stderr(err):
                self.assertEqual(vt.main(["--store", tmp, "fetch", VIDEO_ID]), 1)
            self.assertEqual(captions.call_count, 1)
            self.assertEqual(metadata.call_count, 0)
            self.assertEqual(out.getvalue(), "")
            self.assertEqual(list(Path(tmp).glob("*/*/captions.json")), [])

    def test_metadata_451_restriction_stops_nonzero_without_retry(self):
        with tempfile.TemporaryDirectory() as tmp, \
                patch.object(vt, "fetch_captions", return_value=fixture()) as captions, \
                patch.object(vt, "fetch_video_metadata",
                             side_effect=RuntimeError("451 Unavailable For Legal Reasons")) as metadata:
            out, err = io.StringIO(), io.StringIO()
            with redirect_stdout(out), redirect_stderr(err):
                self.assertEqual(vt.main(["--store", tmp, "fetch", VIDEO_ID]), 1)
            self.assertEqual(captions.call_count, 1)
            self.assertEqual(metadata.call_count, 1)
            self.assertEqual(out.getvalue(), "")
            self.assertIn("restricted", err.getvalue().casefold())
            self.assertEqual(len(list(vt.records(Path(tmp)))), 1)
        with tempfile.TemporaryDirectory() as tmp, \
                patch.object(vt, "fetch_captions", return_value=fixture()), \
                patch.object(vt, "fetch_video_metadata",
                             side_effect=self._status_exception(451)) as metadata:
            out, err = io.StringIO(), io.StringIO()
            with redirect_stdout(out), redirect_stderr(err):
                self.assertEqual(vt.main(["--store", tmp, "fetch", VIDEO_ID]), 1)
            self.assertEqual(metadata.call_count, 1)
            self.assertEqual(out.getvalue(), "")
            self.assertIn("restricted", err.getvalue().casefold())

    @staticmethod
    def _status_exception(status):
        exc = RuntimeError("client error")
        exc.response = SimpleNamespace(status_code=status)
        return exc

    def test_fetch_captions_rejects_consent_redirect_and_status_barriers_before_retry(self):
        public_text = "<html><body>Ordinary public video page.</body></html>"
        cases = {
            "plain consent marker": {"text": "<html>https://consent.youtube.com/save</html>"},
            "html entity consent marker": {"text": "<html>consent&#46;youtube&#46;com/save</html>"},
            "hex entity consent marker": {"text": "<html>consent&#x2e;youtube&#x2e;com/save</html>"},
            "unicode escaped consent marker": {"text": r"<html>consent\u002eyoutube\u002ecom/save</html>"},
            "percent escaped consent marker": {"text": "<html>consent%2Eyoutube%2Ecom/save</html>"},
            "tag split consent marker": {"text": "<html>consent<!--x-->.<span>youtube</span>.com</html>"},
            "redirect 302": {"status": 302, "headers": {"Location": "https://consent.youtube.com/m"}},
            "redirect 301": {"status": 301, "headers": {"location": "https://www.youtube.com/"}},
            "redirect 307 without location": {"status": 307},
            "location header": {"headers": {"Location": "https://www.youtube.com/other"}},
            "http 403": {"status": 403},
            "http 429": {"status": 429},
            "http 451": {"status": 451},
        }
        for name, spec in cases.items():
            with self.subTest(case=name):
                seen = {"requests": [], "cookie_calls": [], "fetches": 0}
                text = spec.get("text", public_text)
                response = SimpleNamespace(
                    status_code=spec.get("status", 200),
                    text=text,
                    content=text.encode("utf-8"),
                    headers=spec.get("headers", {}),
                    url=f"https://www.youtube.com/watch?v={VIDEO_ID}",
                )
                with patch.dict(sys.modules, fake_fetch_modules(lambda: response, seen)), \
                        self.assertRaises(RuntimeError) as raised:
                    vt.fetch_captions(VIDEO_ID, ("en",))
                self.assertIn("restricted", str(raised.exception).casefold())
                self.assertEqual(len(seen["requests"]), 1)
                self.assertEqual(seen["cookie_calls"], [])
                self.assertEqual(seen["fetches"], 0)
                self.assertIs(seen["requests"][0][2]["allow_redirects"], False)

    def test_fetch_captions_preserves_ordinary_public_response(self):
        seen = {"requests": [], "cookie_calls": [], "fetches": 0}
        text = "<html><body>Ordinary public video page.</body></html>"
        response = SimpleNamespace(
            status_code=200,
            text=text,
            content=text.encode("utf-8"),
            headers={},
            url=f"https://www.youtube.com/watch?v={VIDEO_ID}",
        )
        with patch.dict(sys.modules, fake_fetch_modules(lambda: response, seen)):
            result = vt.fetch_captions(VIDEO_ID, ("en",))
        self.assertEqual([item.text for item in result], [item.text for item in fixture()])
        self.assertEqual(len(seen["requests"]), 1)
        self.assertEqual(seen["cookie_calls"], [])
        self.assertEqual(seen["fetches"], 1)
        self.assertIs(seen["requests"][0][2]["allow_redirects"], False)

    def test_real_requests_session_never_persists_or_sends_or_accepts_cookies(self):
        try:
            import requests
            from email.message import Message
        except ImportError:
            self.skipTest("requests is not installed")
        responses = [
            ("<html>ordinary first response</html>", {"Set-Cookie": "visitor=abc; Path=/"}),
            ("<html>ordinary second response</html>", {}),
        ]
        sent = []

        class SyntheticAdapter(requests.adapters.BaseAdapter):
            def send(self, request, stream=False, timeout=None, verify=True, cert=None, proxies=None):
                sent.append(request)
                index = len(sent) - 1
                body, extra_headers = responses[index]
                response = requests.Response()
                response.status_code = 200
                response.url = request.url
                response.request = request
                response.headers = requests.structures.CaseInsensitiveDict(
                    {"Content-Type": "text/html", **extra_headers})
                message = Message()
                for key, value in extra_headers.items():
                    message.add_header(key, value)
                response.raw = SimpleNamespace(
                    _original_response=SimpleNamespace(msg=message),
                    close=lambda: None,
                    read=lambda *args, **kwargs: b"",
                )
                response._content = body.encode("utf-8")
                response.encoding = "utf-8"
                return response

            def close(self):
                pass

        session = vt._caption_http_session(requests)
        session.trust_env = False
        session.mount("https://", SyntheticAdapter())
        try:
            first = session.get("https://example.invalid/first")
            self.assertEqual(first.status_code, 200)
            self.assertIn("ordinary first response", first.text)
            self.assertEqual(dict(session.cookies), {})
            second = session.get("https://example.invalid/second")
            self.assertEqual(second.status_code, 200)
            self.assertIn("ordinary second response", second.text)
            self.assertEqual(len(sent), 2)
            for request in sent:
                self.assertNotIn("cookie", {key.casefold() for key in request.headers})
            self.assertEqual(dict(session.cookies), {})

            caller_cookies = {"session": "must-not-send"}
            before = dict(caller_cookies)
            with self.assertRaises(ValueError):
                session.get("https://example.invalid/third", cookies=caller_cookies)
            self.assertEqual(caller_cookies, before)
            self.assertEqual(len(sent), 2)
            with self.assertRaises(ValueError):
                session.get("https://example.invalid/fourth", headers={"Cookie": "sid=secret"})
            self.assertEqual(len(sent), 2)
        finally:
            session.close()

    def test_import_and_export_lookup_video_directory_metadata(self):
        with tempfile.TemporaryDirectory() as tmp, \
                patch.object(vt, "fetch_captions", side_effect=AssertionError("live fetch forbidden")), \
                patch.object(vt, "fetch_video_metadata", side_effect=AssertionError("live metadata forbidden")):
            root = Path(tmp)
            source_root = root / "source" / VIDEO_ID
            language_dir = source_root / "en"
            language_dir.mkdir(parents=True)
            captions = language_dir / "captions.json"
            record = archive_record()
            record.pop("complete")
            record.pop("completeness")
            captions.write_text(json.dumps(record), encoding="utf-8")
            metadata = {
                "schemaVersion": 1, "videoId": VIDEO_ID, "title": "External Canonical Title",
                "author": "External Author", "source": "archive-export",
                "retrievedAt": "2025-02-03T04:05:06+00:00",
            }
            (source_root / "video.json").write_text(json.dumps(metadata), encoding="utf-8")
            store = root / "store"
            status, directory, saved = vt.import_archive(store, captions)
            self.assertEqual(status, "saved")
            self.assertEqual(saved["completeness"], "unknown")
            self.assertFalse(saved["complete"])
            alias = store / "by-title" / ("external-canonical-title--" + VIDEO_ID)
            self.assertTrue(alias.is_symlink())
            self.assertEqual(alias.resolve(), (store / VIDEO_ID).resolve())
            out = io.StringIO()
            with redirect_stdout(out):
                self.assertEqual(vt.main(["--store", str(store), "list"]), 0)
            exported = json.loads(out.getvalue())["videos"][0]
            self.assertEqual(exported["title"], "External Canonical Title")
            self.assertEqual(exported["author"], "External Author")

    def test_import_rejects_metadata_conflicts_and_symlink_aliases(self):
        metadata = {
            "schemaVersion": 1, "videoId": VIDEO_ID, "title": "Canonical Title",
            "author": "Example", "source": "archive-export",
            "retrievedAt": "2025-02-03T04:05:06+00:00",
        }
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source_root = root / "source" / VIDEO_ID
            language_dir = source_root / "en"
            language_dir.mkdir(parents=True)
            captions = language_dir / "captions.json"
            captions.write_text(json.dumps(archive_record()), encoding="utf-8")
            (source_root / "video.json").write_text(json.dumps(metadata), encoding="utf-8")
            sibling = {**metadata, "title": "Conflicting Language Title"}
            (language_dir / "video.json").write_text(json.dumps(sibling), encoding="utf-8")
            with self.assertRaises(ValueError):
                vt.import_archive(root / "store", captions)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source_root = root / "source" / VIDEO_ID
            language_dir = source_root / "en"
            language_dir.mkdir(parents=True)
            captions = language_dir / "captions.json"
            captions.write_text(json.dumps(archive_record()), encoding="utf-8")
            mismatch = {**metadata, "videoId": "zyxwvutsrqp"}
            (source_root / "video.json").write_text(json.dumps(mismatch), encoding="utf-8")
            with self.assertRaises(ValueError):
                vt.import_archive(root / "store", captions)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source_root = root / "source" / VIDEO_ID
            language_dir = source_root / "en"
            language_dir.mkdir(parents=True)
            captions = language_dir / "captions.json"
            captions.write_text(json.dumps(archive_record()), encoding="utf-8")
            outside = root / "outside-metadata.json"
            outside.write_text(json.dumps(metadata), encoding="utf-8")
            (source_root / "video.json").symlink_to(outside)
            with self.assertRaises(ValueError):
                vt.import_archive(root / "store", captions)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source_root = root / "source" / VIDEO_ID
            language_dir = source_root / "en"
            language_dir.mkdir(parents=True)
            captions = language_dir / "captions.json"
            embedded = archive_record(title="Embedded Title")
            captions.write_text(json.dumps(embedded), encoding="utf-8")
            external = {**metadata, "title": "External Title"}
            (source_root / "video.json").write_text(json.dumps(external), encoding="utf-8")
            with self.assertRaises(ValueError):
                vt.import_archive(root / "store", captions)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source_root = root / "source" / VIDEO_ID
            language_dir = source_root / "en"
            language_dir.mkdir(parents=True)
            captions = language_dir / "captions.json"
            captions.write_text(json.dumps(archive_record()), encoding="utf-8")
            (source_root / "video.json").write_text(json.dumps(metadata), encoding="utf-8")
            store = root / "store"
            index = store / "by-title"
            index.mkdir(parents=True)
            alias = index / ("canonical-title--" + VIDEO_ID)
            alias.symlink_to("../zyxwvutsrqp", target_is_directory=True)
            with self.assertRaises(ValueError):
                vt.import_archive(store, captions)
            self.assertEqual(alias.readlink(), Path("../zyxwvutsrqp"))
            self.assertEqual(list(store.glob("*/*/captions.json")), [])

    def test_missing_fcntl_fails_closed_for_writes(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(vt, "fcntl", None):
            root = Path(tmp)
            html = panel_markup([("0:00", "Visible cue.")])
            with self.assertRaises(RuntimeError):
                vt.import_panel(root, VIDEO_ID, html)
            self.assertEqual(list(root.iterdir()), [])

    def test_direct_save_captions_and_publication_helpers_fail_closed_without_fcntl(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(vt, "fcntl", None):
            root = Path(tmp)
            with self.assertRaises(RuntimeError) as raised:
                vt.save_captions(root, VIDEO_ID, fixture())
            self.assertIn("fail closed", str(raised.exception))
            self.assertEqual(list(root.iterdir()), [])
            with self.assertRaises(RuntimeError):
                vt._publish_record(root, archive_record())
            self.assertEqual(list(root.iterdir()), [])
            with self.assertRaises(RuntimeError):
                vt._write_metadata_locked(root, root, VIDEO_ID, metadata_fixture())
            self.assertEqual(list(root.iterdir()), [])

    def test_lock_adapter_requires_posix_fcntl_and_nofollow(self):
        nofollow_os = SimpleNamespace(O_NOFOLLOW=0x20000)
        complete_fcntl = SimpleNamespace(flock=object(), LOCK_EX=2, LOCK_NB=4)
        self.assertFalse(vt._lock_supported(None, nofollow_os))
        self.assertFalse(vt._lock_supported(SimpleNamespace(flock=object()), nofollow_os))
        self.assertFalse(vt._lock_supported(SimpleNamespace(LOCK_EX=2, LOCK_NB=4), nofollow_os))
        self.assertFalse(vt._lock_supported(complete_fcntl, SimpleNamespace()))
        self.assertTrue(vt._lock_supported(complete_fcntl, nofollow_os))
        for backend in (None, SimpleNamespace(), SimpleNamespace(flock=object())):
            with self.subTest(backend=backend), tempfile.TemporaryDirectory() as tmp:
                with patch.object(vt, "fcntl", backend), self.assertRaises(RuntimeError):
                    with vt.video_lock(Path(tmp), VIDEO_ID):
                        pass
                self.assertEqual(list(Path(tmp).iterdir()), [])

    def test_synthetic_windows_msvcrt_branch_stays_fail_closed(self):
        class FakeMsvcrt:
            LK_UNLCK = 0
            LK_LOCK = 1
            LK_NBLCK = 2

            def __init__(self):
                self.calls = 0

            def locking(self, *args):
                self.calls += 1
                raise AssertionError("Unqualified msvcrt locking must not be used.")

        fake = FakeMsvcrt()
        with tempfile.TemporaryDirectory() as tmp, patch.dict(sys.modules, {"msvcrt": fake}), \
                patch.object(vt, "fcntl", None):
            root = Path(tmp)
            html = panel_markup([("0:00", "Visible cue.")])
            with self.assertRaises(RuntimeError) as raised:
                vt.import_panel(root, VIDEO_ID, html)
            message = str(raised.exception)
            self.assertIn("fail closed", message)
            self.assertIn("msvcrt", message)
            self.assertEqual(fake.calls, 0)
            self.assertEqual(list(root.iterdir()), [])

    def test_read_only_commands_work_without_fcntl(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            vt.save_captions(root, VIDEO_ID, fixture())
            with patch.object(vt, "fcntl", None):
                out = io.StringIO()
                with redirect_stdout(out):
                    self.assertEqual(vt.main(["--store", tmp, "list"]), 0)
                payload = json.loads(out.getvalue())
            self.assertEqual(payload["videos"][0]["videoId"], VIDEO_ID)


def no_captions_fetcher(video_id, languages):
    raise ValueError("No captions are available for this video.")


def forbidden_call(*args, **kwargs):
    raise AssertionError("unexpected dependency call")


def srt_document(*cues):
    blocks = []
    for index, (start, end, text) in enumerate(cues, 1):
        blocks.append(f"{index}\n{start} --> {end}\n{text}\n")
    return "\n".join(blocks)


class ToolResult:
    def __init__(self, returncode=0, stdout="", stderr="", outputExceeded=False, timedOut=False):
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr
        self.outputExceeded = outputExceeded
        self.timedOut = timedOut


def tool_runner(calls, handler):
    def runner(argv, *, cwd, env, timeout):
        calls.append({"argv": list(argv), "cwd": Path(cwd), "env": dict(env), "timeout": timeout})
        return handler(list(argv), Path(cwd), dict(env))

    return runner


def structured_tool_runner(calls, *, child_handler=None, audio_handler=None,
                           ffprobe_handler=None,
                           subtitle_stderr="There are no subtitles for the requested languages"):
    def handler(argv, cwd, env):
        if (argv and argv[0] == sys.executable and len(argv) >= 5 and
                argv[4] == vt.ASR_WORKER_SCRIPT):
            if child_handler is not None:
                return child_handler(argv, cwd, env)
            return ToolResult(0, stdout=json.dumps({"ok": True}) + "\n")
        if argv and Path(argv[0]).name == "ffprobe":
            if ffprobe_handler is not None:
                return ffprobe_handler(argv, cwd, env)
            return ToolResult(0, stdout=json.dumps({"streams": [{"codec_type": "audio"}]}) + "\n")
        if "-f" in argv:
            if audio_handler is not None:
                return audio_handler(argv, cwd, env)
            (cwd / "audio.m4a").write_bytes(b"synthetic-audio-bytes")
            return ToolResult(0)
        return ToolResult(1, stderr=subtitle_stderr)

    return tool_runner(calls, handler)


def write_asr_result_file(argv, payload, *, returncode=0, stdout=None):
    Path(argv[9]).write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    if stdout is None:
        stdout = json.dumps({"ok": True}) + "\n"
    return ToolResult(returncode, stdout=stdout)


def which_mapping(mapping, calls=None):
    def which(name):
        if calls is not None:
            calls.append(name)
        return mapping.get(name)

    return which


def transcript_fixture(*, generated=False, language_code="en", language="English",
                       video_id=VIDEO_ID):
    transcript = Captions(fixture())
    transcript.is_generated = generated
    transcript.language_code = language_code
    transcript.language = language
    transcript.video_id = video_id
    return transcript


def model_directory(root, name="asr-model", content=b"synthetic-local-model"):
    path = root / name
    path.mkdir(parents=True)
    (path / "model.bin").write_bytes(content)
    return path


def raising(exception):
    def handler(*args, **kwargs):
        raise exception

    return handler


class FakeAsrEngine:
    def __init__(self, handler):
        self.calls = []
        self.handler = handler

    def transcribe(self, audio_path, **kwargs):
        self.calls.append({"audio": audio_path, **kwargs})
        return self.handler(audio_path, kwargs)


class StepClock:
    def __init__(self, values):
        self.values = list(values)
        self.index = 0

    def __call__(self):
        if not self.values:
            return 0.0
        value = self.values[min(self.index, len(self.values) - 1)]
        self.index += 1
        return value


class TieredAcquireTests(unittest.TestCase):
    def test_acquire_cache_short_circuit_zero_tools_and_preserves_complete_record(self):
        with tempfile.TemporaryDirectory() as tmp, \
                patch.object(vt, "fetch_video_metadata", side_effect=AssertionError("metadata forbidden")):
            root = Path(tmp)
            target = root / VIDEO_ID / "en"
            target.mkdir(parents=True)
            record = archive_record(complete=True, completeness="complete")
            path = target / "captions.json"
            original = json.dumps(record, ensure_ascii=False, indent=2) + "\n"
            path.write_text(original, encoding="utf-8")
            deps = vt.AcquireDeps(
                caption_fetcher=forbidden_call, which=forbidden_call,
                runner=forbidden_call, asr_engine_factory=forbidden_call)
            result = vt.acquire_transcript(
                root, VIDEO_ID, languages=("en",), allow_audio_download=True,
                local_asr_model=root / "missing-model", deps=deps)
            self.assertEqual(result["status"], "cached")
            self.assertEqual(result["attempts"], [{"stage": "cache", "method": "cache", "outcome": "hit"}])
            self.assertTrue(result["complete"])
            self.assertEqual(result["completeness"], "complete")
            self.assertEqual(path.read_text(encoding="utf-8"), original)
            self.assertFalse((root / ".locks").exists())
            self.assertFalse(list(root.glob(".acquire-*")))
            self.assertFalse(list(root.rglob(".pending-*")))

    def test_acquire_cli_rejects_cached_non_string_completeness_as_structured_invalid_input(self):
        for name, completeness in (("list", []), ("object", {})):
            with self.subTest(completeness=name), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                target = root / VIDEO_ID / "en"
                target.mkdir(parents=True)
                path = target / "captions.json"
                original = json.dumps(
                    archive_record(completeness=completeness), ensure_ascii=False,
                    indent=2) + "\n"
                path.write_text(original, encoding="utf-8")
                out, err = io.StringIO(), io.StringIO()
                with patch.object(vt, "fetch_captions",
                                  side_effect=AssertionError("caption fetch forbidden")), \
                        patch.object(vt, "fetch_video_metadata",
                                     side_effect=AssertionError("metadata forbidden")), \
                        patch.object(vt, "_run_subprocess",
                                     side_effect=AssertionError("subprocess forbidden")), \
                        patch.object(vt.shutil, "which",
                                     side_effect=AssertionError("tool lookup forbidden")):
                    with redirect_stdout(out), redirect_stderr(err):
                        self.assertEqual(vt.main(
                            ["--store", tmp, "acquire", VIDEO_ID, "--language", "en"]), 1)
                payload = json.loads(out.getvalue())
                self.assertEqual(payload["status"], "failed")
                self.assertEqual(payload["reason"], "INVALID_INPUT")
                self.assertEqual(payload["error"]["code"], "INVALID_INPUT")
                self.assertEqual(payload["error"]["stage"], "cache")
                self.assertEqual(payload["attempts"], [{
                    "stage": "cache", "method": "cache", "outcome": "invalid-input",
                    "detail": "Cached caption record is invalid; refusing to overwrite.",
                }])
                self.assertEqual(payload["nextAction"]["kind"], "fix-input")
                self.assertIn("INVALID_INPUT", err.getvalue())
                self.assertNotIn("TypeError", err.getvalue())
                self.assertEqual(path.read_text(encoding="utf-8"), original)
                self.assertFalse((root / ".locks").exists())
                self.assertFalse(list(root.glob(".acquire-*")))
                self.assertFalse(list(root.rglob(".pending-*")))
                self.assertEqual(
                    [item.relative_to(root).as_posix() for item in root.rglob("*")
                     if item.is_file()],
                    [f"{VIDEO_ID}/en/captions.json"])

    def test_acquire_cli_valid_cached_record_baseline_preserves_bytes_and_tools(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / VIDEO_ID / "en"
            target.mkdir(parents=True)
            path = target / "captions.json"
            original = json.dumps(
                archive_record(complete=True, completeness="complete"),
                ensure_ascii=False, indent=2) + "\n"
            path.write_text(original, encoding="utf-8")
            out, err = io.StringIO(), io.StringIO()
            with patch.object(vt, "fetch_captions",
                              side_effect=AssertionError("caption fetch forbidden")), \
                    patch.object(vt, "fetch_video_metadata",
                                 side_effect=AssertionError("metadata forbidden")), \
                    patch.object(vt, "_run_subprocess",
                                 side_effect=AssertionError("subprocess forbidden")), \
                    patch.object(vt.shutil, "which",
                                 side_effect=AssertionError("tool lookup forbidden")):
                with redirect_stdout(out), redirect_stderr(err):
                    self.assertEqual(vt.main(
                        ["--store", tmp, "acquire", VIDEO_ID, "--language", "en"]), 0)
            payload = json.loads(out.getvalue())
            self.assertEqual(payload["status"], "cached")
            self.assertTrue(payload["complete"])
            self.assertEqual(payload["completeness"], "complete")
            self.assertEqual(payload["attempts"], [{
                "stage": "cache", "method": "cache", "outcome": "hit",
            }])
            self.assertEqual(err.getvalue(), "")
            self.assertEqual(path.read_text(encoding="utf-8"), original)
            self.assertFalse((root / ".locks").exists())
            self.assertFalse(list(root.glob(".acquire-*")))
            self.assertFalse(list(root.rglob(".pending-*")))

    def test_acquire_cache_miss_caption_api_saves_provenance_and_reuses_cache(self):
        for generated, kind in ((False, "native-manual-captions"),
                                (True, "native-automatic-captions")):
            with self.subTest(generated=generated), tempfile.TemporaryDirectory() as tmp, \
                    patch.object(vt, "fetch_video_metadata", side_effect=AssertionError("metadata forbidden")):
                root = Path(tmp)
                counts = {"fetch": 0}

                def fetcher(video_id, languages, generated=generated):
                    counts["fetch"] += 1
                    return transcript_fixture(generated=generated)

                deps = vt.AcquireDeps(
                    caption_fetcher=fetcher, which=forbidden_call,
                    runner=forbidden_call, asr_engine_factory=forbidden_call)
                result = vt.acquire_transcript(root, VIDEO_ID, languages=("en",), deps=deps)
                self.assertEqual(result["status"], "saved")
                self.assertEqual(counts["fetch"], 1)
                self.assertEqual(result["isGenerated"], generated)
                self.assertEqual(result["provenance"]["kind"], kind)
                self.assertEqual(result["provenance"]["origin"], "native-captions")
                self.assertEqual(result["provenance"]["method"], "caption-api")
                self.assertEqual(result["provenance"]["languageCode"], "en")
                self.assertFalse(result["complete"])
                self.assertEqual(result["completeness"], "unknown")
                record = vt.read_record(root / VIDEO_ID / "en" / "captions.json")
                self.assertEqual(record["snippets"][0]["start"], 1.25)
                self.assertEqual(record["provenance"]["kind"], kind)
                self.assertEqual([item["method"] for item in result["attempts"]],
                                 ["cache", "caption-api"])
                second = vt.acquire_transcript(root, VIDEO_ID, languages=("en",), deps=deps)
                self.assertEqual(second["status"], "cached")
                self.assertEqual(counts["fetch"], 1)
                self.assertEqual(second["provenance"]["kind"], kind)
                self.assertEqual(len(list(vt.records(root))), 1)
                self.assertFalse(list(root.rglob(".pending-*")))

    def test_acquire_ytdlp_subtitle_only_manual_argv_sanitized_env_and_cleanup(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            keep = root / "keep-unrelated.txt"
            keep.write_text("preserve", encoding="utf-8")
            calls = []
            which_calls = []
            srt = srt_document(
                ("00:00:01,000", "00:00:02,500", "Hello &amp; <i>world</i>"),
                ("00:00:03,000", "00:00:04,000", "Second line."))

            def handler(argv, cwd, env):
                self.assertIsInstance(argv, list)
                self.assertIn("--write-subs", argv)
                self.assertNotIn("--write-auto-subs", argv)
                (cwd / "subtitles.en.srt").write_text(srt, encoding="utf-8")
                return ToolResult(0)

            deps = vt.AcquireDeps(
                caption_fetcher=no_captions_fetcher,
                which=which_mapping({"yt-dlp": "/opt/bin/yt-dlp", "ffmpeg": "/opt/bin/ffmpeg"}, which_calls),
                runner=tool_runner(calls, handler),
                asr_engine_factory=forbidden_call)
            result = vt.acquire_transcript(root, VIDEO_ID, languages=("en",), deps=deps)
            self.assertEqual(result["status"], "saved")
            self.assertEqual(len(calls), 1)
            self.assertIn("yt-dlp", which_calls)
            self.assertIn("ffmpeg", which_calls)
            argv = calls[0]["argv"]
            for flag, value in (("--retries", "0"), ("--sub-langs", "en"),
                                ("--sub-format", "srt"), ("--convert-subs", "srt")):
                self.assertIn(flag, argv)
                self.assertEqual(argv[argv.index(flag) + 1], value)
            for flag in ("--ignore-config", "--no-cookies", "--no-playlist", "--no-progress",
                         "--no-mark-watched", "--skip-download", "--write-subs"):
                self.assertIn(flag, argv)
            for flag in ("--write-auto-subs", "--write-thumbnail", "--write-info-json",
                         "--embed-subs", "--cookies-from-browser", "--proxy", "-x",
                         "--audio-format"):
                self.assertNotIn(flag, argv)
            for token in argv:
                self.assertNotIn("bestaudio", token)
                self.assertNotIn("bestvideo", token)
            self.assertEqual(argv[-1], f"https://www.youtube.com/watch?v={VIDEO_ID}")
            cwd = calls[0]["cwd"]
            self.assertTrue(str(cwd).startswith(str(root)))
            env = calls[0]["env"]
            for key in env:
                self.assertNotIn("PROXY", key.upper())
                self.assertNotIn("COOKIE", key.upper())
            home = Path(env["HOME"])
            self.assertNotEqual(home, Path.home())
            self.assertTrue(str(home).startswith(str(cwd.parent.parent)))
            self.assertFalse(cwd.exists())
            self.assertFalse(cwd.parent.parent.exists())
            self.assertFalse(home.exists())
            self.assertTrue(keep.exists())
            self.assertFalse(list(root.glob(".acquire-*")))
            self.assertFalse(list(root.rglob(".pending-*")))
            record = vt.read_record(root / VIDEO_ID / "en" / "captions.json")
            self.assertIs(record["isGenerated"], False)
            self.assertEqual(record["provenance"]["kind"], "native-manual-captions")
            self.assertEqual(record["provenance"]["method"], "yt-dlp-subtitles")
            self.assertEqual(record["snippets"][0],
                             {"start": 1.0, "duration": 1.5, "text": "Hello & world"})
            self.assertEqual(record["snippets"][1]["text"], "Second line.")
            self.assertIn("native manual captions", (root / VIDEO_ID / "en" / "transcript.md").read_text())

    def test_acquire_ytdlp_auto_only_when_manual_absent_and_no_ffmpeg_omits_conversion(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            calls = []
            srt = srt_document(("00:00:02,000", "00:00:03,000", "Auto track."))

            def handler(argv, cwd, env):
                if "--write-auto-subs" in argv:
                    (cwd / "subtitles.en.srt").write_text(srt, encoding="utf-8")
                    return ToolResult(0)
                return ToolResult(1, stderr="There are no subtitles for the requested languages")

            deps = vt.AcquireDeps(
                caption_fetcher=no_captions_fetcher,
                which=which_mapping({"yt-dlp": "/opt/bin/yt-dlp"}),
                runner=tool_runner(calls, handler),
                asr_engine_factory=forbidden_call)
            result = vt.acquire_transcript(root, VIDEO_ID, languages=("en",), deps=deps)
            self.assertEqual(result["status"], "saved")
            self.assertEqual(len(calls), 2)
            manual, automatic = calls[0]["argv"], calls[1]["argv"]
            self.assertIn("--write-subs", manual)
            self.assertNotIn("--write-auto-subs", manual)
            self.assertNotIn("--convert-subs", manual)
            self.assertIn("--write-auto-subs", automatic)
            self.assertNotIn("--write-subs", automatic)
            self.assertNotIn("--convert-subs", automatic)
            for argv in (manual, automatic):
                self.assertIn("--skip-download", argv)
                self.assertEqual(argv[argv.index("--sub-langs") + 1], "en")
                self.assertEqual(argv[argv.index("--sub-format") + 1], "srt")
            record = vt.read_record(root / VIDEO_ID / "en" / "captions.json")
            self.assertIs(record["isGenerated"], True)
            self.assertEqual(record["provenance"]["kind"], "native-automatic-captions")
            self.assertEqual(record["provenance"]["method"], "yt-dlp-subtitles")
            self.assertEqual([item["outcome"] for item in result["attempts"]],
                             ["miss", "no-captions", "no-captions", "saved"])

    def test_parse_srt_valid_and_rejection_matrix(self):
        valid = srt_document(
            ("00:00:01,000", "00:00:02,000", "First &amp; <i>cue</i>."),
            ("00:00:02,500", "00:00:04,000", "Second cue."))
        parsed = vt.parse_srt(valid)
        self.assertEqual(parsed, [
            {"start": 1.0, "duration": 1.0, "text": "First & cue."},
            {"start": 2.5, "duration": 1.5, "text": "Second cue."},
        ])
        self.assertEqual(vt.parse_srt(b"\xef\xbb\xbf" + valid.encode("utf-8")), parsed)
        invalid = {
            "empty": "",
            "bad utf8": b"\xff\xfe",
            "nul": valid.replace("First", "Fi\x00rst"),
            "control": valid.replace("First", "Fi\x01rst"),
            "malformed timing": "1\n00:00:01 --> 00:00:02\nText\n",
            "bad minutes": "1\n00:60:01,000 --> 00:00:02,000\nText\n",
            "bad millis": "1\n00:00:01,00 --> 00:00:02,000\nText\n",
            "reversed": "1\n00:00:03,000 --> 00:00:02,000\nText\n",
            "missing text": "1\n00:00:01,000 --> 00:00:02,000\n",
            "duplicate timestamp": srt_document(
                ("00:00:01,000", "00:00:02,000", "One."),
                ("00:00:01,000", "00:00:02,000", "Two.")),
            "out of order": srt_document(
                ("00:00:03,000", "00:00:04,000", "One."),
                ("00:00:01,000", "00:00:02,000", "Two.")),
            "forbidden tag": "1\n00:00:01,000 --> 00:00:02,000\n<script>x</script>\n",
            "malformed tag": "1\n00:00:01,000 --> 00:00:02,000\nBroken <i\n",
            "only tag": "1\n00:00:01,000 --> 00:00:02,000\n<i></i>\n",
        }
        for name, source in invalid.items():
            with self.subTest(case=name), self.assertRaises(ValueError):
                vt.parse_srt(source)
        with patch.object(vt, "MAX_SRT_BYTES", 10):
            with self.assertRaises(ValueError):
                vt.parse_srt(valid)
        with patch.object(vt, "MAX_SNIPPETS", 1):
            with self.assertRaises(ValueError):
                vt.parse_srt(valid)

    def test_acquire_rejects_malformed_ambiguous_translated_and_unexpected_subtitles(self):
        valid = srt_document(("00:00:01,000", "00:00:02,000", "Synthetic."))
        cases = {
            "malformed": lambda cwd, root: (cwd / "subtitles.en.srt").write_text("not srt", encoding="utf-8"),
            "language-less": lambda cwd, root: (cwd / "subtitles.srt").write_text(valid, encoding="utf-8"),
            "video id only": lambda cwd, root: (cwd / f"{VIDEO_ID}.srt").write_text(valid, encoding="utf-8"),
            "video id language slot": lambda cwd, root: (
                (cwd / f"subtitles.{VIDEO_ID}.srt").write_text(valid, encoding="utf-8")),
            "ambiguous": lambda cwd, root: (
                (cwd / "subtitles.en.srt").write_text(valid, encoding="utf-8"),
                (cwd / "subtitles.en-US.srt").write_text(valid, encoding="utf-8")),
            "translated": lambda cwd, root: (cwd / "subtitles.de.srt").write_text(valid, encoding="utf-8"),
            "wrong format": lambda cwd, root: (cwd / "subtitles.vtt").write_text(valid, encoding="utf-8"),
            "extra asset": lambda cwd, root: (
                (cwd / "subtitles.en.srt").write_text(valid, encoding="utf-8"),
                (cwd / "thumb.jpg").write_bytes(b"image")),
            "image only": lambda cwd, root: (cwd / "thumb.jpg").write_bytes(b"image"),
            "symlink output": lambda cwd, root: (
                (root / "outside.txt").write_text("keep", encoding="utf-8"),
                (cwd / "subtitles.en.srt").symlink_to(root / "outside.txt")),
        }
        for name, writer in cases.items():
            with self.subTest(case=name), tempfile.TemporaryDirectory() as tmp, \
                    patch.object(vt, "fetch_video_metadata", side_effect=AssertionError("metadata forbidden")):
                root = Path(tmp)
                model = model_directory(root)
                calls = []
                deps = vt.AcquireDeps(
                    caption_fetcher=no_captions_fetcher,
                    which=which_mapping({"yt-dlp": "/opt/bin/yt-dlp", "ffmpeg": "/opt/bin/ffmpeg"}),
                    runner=tool_runner(calls, lambda argv, cwd, env, writer=writer: (
                        writer(cwd, root), ToolResult(0))[1]),
                    asr_engine_factory=forbidden_call)
                result = vt.acquire_transcript(
                    root, VIDEO_ID, languages=("en",), allow_audio_download=True,
                    local_asr_model=model, deps=deps)
                self.assertEqual(result["status"], "failed")
                self.assertEqual(result["reason"], "INVALID_INPUT")
                self.assertEqual(result["error"]["stage"], "native-captions")
                self.assertEqual(result["nextAction"]["kind"], "manual-browser-transcript-fallback")
                self.assertIn(f"--video {VIDEO_ID}", result["nextAction"]["command"])
                self.assertNotIn(str(root), json.dumps(result))
                self.assertEqual(len(calls), 1)
                self.assertNotIn("-f", calls[0]["argv"])
                self.assertEqual([item["outcome"] for item in result["attempts"]][-1], "invalid-input")
                self.assertFalse(list(root.glob(".acquire-*")))
                self.assertFalse(list(root.rglob(".pending-*")))
                self.assertFalse(list(root.glob("*/*/captions.json")))
                if name == "symlink output":
                    self.assertEqual((root / "outside.txt").read_text(encoding="utf-8"), "keep")

    def test_acquire_no_captions_browser_last_and_audio_authorization_gating(self):
        with tempfile.TemporaryDirectory() as tmp, \
                patch.object(vt, "fetch_video_metadata", side_effect=AssertionError("metadata forbidden")):
            root = Path(tmp)
            keep = root / "keep.txt"
            keep.write_text("keep", encoding="utf-8")
            calls = []
            deps = vt.AcquireDeps(
                caption_fetcher=no_captions_fetcher,
                which=which_mapping({"yt-dlp": "/opt/bin/yt-dlp"}),
                runner=tool_runner(calls, lambda argv, cwd, env: ToolResult(
                    1, stderr="There are no subtitles for the requested languages")),
                asr_engine_factory=forbidden_call)
            result = vt.acquire_transcript(root, VIDEO_ID, languages=("en",), deps=deps)
            self.assertEqual(result["status"], "failed")
            self.assertEqual(result["reason"], "NO_CAPTIONS")
            self.assertEqual(result["error"]["stage"], "native-captions")
            self.assertFalse(result["error"]["retryable"])
            self.assertEqual(result["nextAction"]["kind"], "manual-browser-transcript-fallback")
            self.assertIn("import panel.html", result["nextAction"]["command"])
            self.assertIn(f"--video {VIDEO_ID}", result["nextAction"]["command"])
            self.assertIn("--language-code en", result["nextAction"]["command"])
            self.assertEqual(result["nextAction"]["completeness"], "unknown")
            self.assertNotIn(str(root), json.dumps(result))
            self.assertEqual(len(calls), 2)
            for call in calls:
                self.assertNotIn("-f", call["argv"])
                for token in call["argv"]:
                    self.assertNotIn("bestaudio", token)
            outcomes = [item["outcome"] for item in result["attempts"]]
            self.assertEqual(outcomes[-1], "skipped")
            self.assertEqual(result["attempts"][-1]["detail"], "Audio-only download was not authorized.")
            self.assertTrue(keep.exists())
            self.assertFalse(list(root.glob(".acquire-*")))
            self.assertFalse(list(root.glob("*/*/captions.json")))
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            calls = []
            deps = vt.AcquireDeps(
                caption_fetcher=no_captions_fetcher,
                which=which_mapping({"yt-dlp": "/opt/bin/yt-dlp"}),
                runner=tool_runner(calls, lambda argv, cwd, env: ToolResult(
                    0, stderr="There are no subtitles for the requested languages")),
                asr_engine_factory=forbidden_call)
            result = vt.acquire_transcript(
                root, VIDEO_ID, languages=("en",), allow_audio_download=True, deps=deps)
            self.assertEqual(result["reason"], "NO_CAPTIONS")
            self.assertEqual(len(calls), 2)
            self.assertEqual(result["attempts"][-1]["detail"], "Local ASR was not requested.")
            for call in calls:
                self.assertNotIn("-f", call["argv"])
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            model = model_directory(root)
            deps = vt.AcquireDeps(
                caption_fetcher=forbidden_call, which=forbidden_call,
                runner=forbidden_call, asr_engine_factory=forbidden_call)
            result = vt.acquire_transcript(
                root, VIDEO_ID, languages=("en",), local_asr_model=model, deps=deps)
            self.assertEqual(result["reason"], "INVALID_INPUT")
            self.assertEqual(result["error"]["stage"], "input")
            self.assertEqual(result["nextAction"]["kind"], "fix-input")
            self.assertFalse(list(root.glob("*/*/captions.json")))

    def test_acquire_blocked_is_terminal_across_markers_and_backends(self):
        barriers = (
            "HTTP 401 Unauthorized", "403 Forbidden", "IP blocked",
            "429 Too Many Requests", "members-only content", "DRM protected",
            "not available in your country", "captcha challenge",
            "consent.youtube.com", "redirect blocked", "sign in required",
            "login required", "This video is age-restricted",
            "This video is private.", "available to this channel's members",
            "members of this channel", "channel members",
            "YouTube is blocking requests from your IP.",
            "YouTube is blocking your request.", "RequestBlocked",
            "This video is blocked in your country", "blocked in your country",
            "unavailable in your region", "not available in this region",
            "blocked in your region", "redirecting", "IpBlocked",
        )
        for marker in barriers:
            with self.subTest(backend="caption-api", marker=marker), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                model = model_directory(root)
                calls = []
                which_calls = []

                def fetcher(video_id, languages, marker=marker):
                    raise RuntimeError(marker)

                deps = vt.AcquireDeps(
                    caption_fetcher=fetcher,
                    which=which_mapping({"yt-dlp": "/opt/bin/yt-dlp"}, which_calls),
                    runner=tool_runner(calls, forbidden_call),
                    asr_engine_factory=forbidden_call)
                result = vt.acquire_transcript(
                    root, VIDEO_ID, languages=("en",), allow_audio_download=True,
                    local_asr_model=model, deps=deps)
                self.assertEqual(result["reason"], "BLOCKED")
                self.assertEqual(result["error"]["stage"], "native-captions")
                self.assertFalse(result["error"]["retryable"])
                self.assertEqual(result["nextAction"]["kind"], "stop")
                self.assertNotIn("command", result["nextAction"])
                self.assertNotIn("manual-browser-transcript-fallback", json.dumps(result))
                self.assertEqual(result["attempts"][-1]["outcome"], "blocked")
                self.assertEqual(len(calls), 0)
                self.assertEqual(which_calls, [])
                self.assertNotIn(str(root), json.dumps(result))
                self.assertFalse(list(root.glob(".acquire-*")))
                self.assertFalse(list(root.glob("*/*/captions.json")))
            with self.subTest(backend="yt-dlp", marker=marker), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                model = model_directory(root)
                calls = []
                deps = vt.AcquireDeps(
                    caption_fetcher=no_captions_fetcher,
                    which=which_mapping({"yt-dlp": "/opt/bin/yt-dlp", "ffmpeg": "/opt/bin/ffmpeg"}),
                    runner=tool_runner(calls, lambda argv, cwd, env, marker=marker: ToolResult(1, stderr=marker)),
                    asr_engine_factory=forbidden_call)
                result = vt.acquire_transcript(
                    root, VIDEO_ID, languages=("en",), allow_audio_download=True,
                    local_asr_model=model, deps=deps)
                self.assertEqual(result["reason"], "BLOCKED")
                self.assertEqual(result["error"]["stage"], "native-captions")
                self.assertEqual(result["nextAction"]["kind"], "stop")
                self.assertNotIn("manual-browser-transcript-fallback", json.dumps(result))
                self.assertEqual(len(calls), 1)
                self.assertEqual(calls[0]["argv"].count("--write-subs"), 1)
                self.assertNotIn("--write-auto-subs", calls[0]["argv"])
                self.assertNotIn("-f", calls[0]["argv"])
                self.assertEqual(result["attempts"][-1]["outcome"], "blocked")
                self.assertNotIn(str(root), json.dumps(result))
                self.assertFalse(list(root.glob(".acquire-*")))
                self.assertFalse(list(root.glob("*/*/captions.json")))

    def test_acquire_missing_tools_fall_through_when_not_restricted_and_browser_last(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fetch_calls = []
            which_calls = []

            def fetcher(video_id, languages):
                fetch_calls.append(1)
                raise ModuleNotFoundError("No module named youtube_transcript_api")

            deps = vt.AcquireDeps(
                caption_fetcher=fetcher, which=which_mapping({}, which_calls),
                runner=forbidden_call, asr_engine_factory=forbidden_call)
            result = vt.acquire_transcript(root, VIDEO_ID, languages=("en",), deps=deps)
            self.assertEqual(result["reason"], "MISSING_TOOL")
            self.assertEqual(result["nextAction"]["kind"], "manual-browser-transcript-fallback")
            self.assertEqual(result["attempts"][1]["detail"], "Caption API dependency is not installed.")
            self.assertEqual(result["attempts"][2]["outcome"], "missing-tool")
            self.assertEqual(result["attempts"][-1]["outcome"], "skipped")
            self.assertEqual(len(fetch_calls), 1)
            self.assertEqual(which_calls, ["yt-dlp"])
            self.assertFalse(list(root.glob("*/*/captions.json")))
            self.assertFalse(list(root.glob(".acquire-*")))
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            calls = []
            srt = srt_document(("00:00:01,000", "00:00:02,000", "Fallback subtitle."))

            def fetcher(video_id, languages):
                raise ModuleNotFoundError("No module named youtube_transcript_api")

            def handler(argv, cwd, env):
                if "--write-subs" in argv:
                    (cwd / "subtitles.en.srt").write_text(srt, encoding="utf-8")
                    return ToolResult(0)
                return ToolResult(1, stderr="no subtitles")

            deps = vt.AcquireDeps(
                caption_fetcher=fetcher, which=which_mapping({"yt-dlp": "/opt/bin/yt-dlp"}),
                runner=tool_runner(calls, handler), asr_engine_factory=forbidden_call)
            result = vt.acquire_transcript(root, VIDEO_ID, languages=("en",), deps=deps)
            self.assertEqual(result["status"], "saved")
            self.assertEqual([item["outcome"] for item in result["attempts"]],
                             ["miss", "missing-tool", "saved"])
            self.assertEqual(result["provenance"]["method"], "yt-dlp-subtitles")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            model = model_directory(root)
            calls = []
            factory_calls = []

            def factory(path):
                factory_calls.append(path)
                return FakeAsrEngine(lambda audio, kwargs: ([], SimpleNamespace(language="en")))

            deps = vt.AcquireDeps(
                caption_fetcher=no_captions_fetcher, which=which_mapping({}),
                runner=tool_runner(calls, forbidden_call), asr_engine_factory=factory)
            result = vt.acquire_transcript(
                root, VIDEO_ID, languages=("en",), allow_audio_download=True,
                local_asr_model=model, deps=deps)
            self.assertEqual(result["reason"], "MISSING_TOOL")
            self.assertEqual(result["nextAction"]["kind"], "manual-browser-transcript-fallback")
            self.assertEqual(len(calls), 0)
            self.assertEqual(len(factory_calls), 1)
            self.assertEqual(result["attempts"][-1]["outcome"], "missing-tool")
            self.assertEqual(result["attempts"][-1]["method"], "yt-dlp-audio-only")
            self.assertFalse(list(root.glob(".acquire-*")))
            self.assertFalse(list(root.glob("*/*/captions.json")))

    def test_acquire_transient_failures_skip_audio_and_offer_browser_last(self):
        for mode in ("exception", "timed_out", "output_exceeded"):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                model = model_directory(root)
                calls = []

                def fetcher(video_id, languages):
                    raise TimeoutError("timed out")

                if mode == "exception":
                    handler = lambda argv, cwd, env: ToolResult(1, stderr="temporary network failure")
                elif mode == "timed_out":
                    handler = lambda argv, cwd, env: ToolResult(0, timedOut=True)
                else:
                    handler = lambda argv, cwd, env: ToolResult(0, outputExceeded=True)

                deps = vt.AcquireDeps(
                    caption_fetcher=fetcher,
                    which=which_mapping({"yt-dlp": "/opt/bin/yt-dlp", "ffmpeg": "/opt/bin/ffmpeg"}),
                    runner=tool_runner(calls, handler), asr_engine_factory=forbidden_call)
                result = vt.acquire_transcript(
                    root, VIDEO_ID, languages=("en",), allow_audio_download=True,
                    local_asr_model=model, deps=deps)
                self.assertEqual(result["status"], "failed")
                self.assertEqual(result["reason"], "TRANSIENT_FAILURE")
                self.assertTrue(result["error"]["retryable"])
                self.assertEqual(result["nextAction"]["kind"], "manual-browser-transcript-fallback")
                self.assertEqual(len(calls), 1)
                self.assertNotIn("-f", calls[0]["argv"])
                self.assertEqual([item["outcome"] for item in result["attempts"]],
                                 ["miss", "transient-failure", "transient-failure"])
                self.assertFalse(list(root.glob(".acquire-*")))
                self.assertFalse(list(root.glob("*/*/captions.json")))

    def test_acquire_authorized_audio_asr_success_args_provenance_and_cleanup(self):
        with tempfile.TemporaryDirectory() as tmp, \
                patch.object(vt, "fetch_video_metadata", side_effect=AssertionError("metadata forbidden")):
            root = Path(tmp)
            keep = root / "keep-sibling.txt"
            keep.write_text("keep", encoding="utf-8")
            model = model_directory(root)
            calls = []
            audio_bytes = b"synthetic-audio-bytes"
            engine_state = {}

            class Engine:
                def transcribe(self, audio_path, **kwargs):
                    engine_state["path"] = audio_path
                    engine_state["exists"] = Path(audio_path).is_file()
                    engine_state["kwargs"] = kwargs
                    return ([
                        SimpleNamespace(start=0.25, end=1.75, text="Synthetic local speech."),
                        SimpleNamespace(start=2.0, end=3.5, text="Second local segment."),
                    ], SimpleNamespace(language="en"))

            factory_calls = []

            def factory(path):
                factory_calls.append(path)
                return Engine()

            def handler(argv, cwd, env):
                if "-f" in argv:
                    self.assertNotIn("--skip-download", argv)
                    self.assertEqual(argv[argv.index("-f") + 1], "bestaudio")
                    (cwd / "audio.m4a").write_bytes(audio_bytes)
                    return ToolResult(0)
                return ToolResult(1, stderr="There are no subtitles for the requested languages")

            deps = vt.AcquireDeps(
                caption_fetcher=no_captions_fetcher,
                which=which_mapping({"yt-dlp": "/opt/bin/yt-dlp", "ffmpeg": "/opt/bin/ffmpeg"}),
                runner=tool_runner(calls, handler), asr_engine_factory=factory)
            result = vt.acquire_transcript(
                root, VIDEO_ID, languages=("en",), allow_audio_download=True,
                local_asr_model=model, deps=deps)
            self.assertEqual(result["status"], "saved")
            self.assertEqual(factory_calls, [model])
            self.assertEqual(len(calls), 3)
            audio_calls = [call for call in calls if "-f" in call["argv"]]
            self.assertEqual(len(audio_calls), 1)
            audio_call = audio_calls[0]
            argv = audio_call["argv"]
            self.assertIsInstance(argv, list)
            self.assertEqual(argv[argv.index("-f") + 1], "bestaudio")
            self.assertIn("--max-filesize", argv)
            self.assertEqual(argv[argv.index("--max-filesize") + 1], str(vt.MAX_AUDIO_BYTES))
            for flag in ("--ignore-config", "--no-cookies", "--no-playlist", "--no-progress",
                         "--no-mark-watched", "--retries"):
                self.assertIn(flag, argv)
            for flag in ("--skip-download", "--write-subs", "--write-auto-subs",
                         "--write-thumbnail", "--extract-audio", "-x", "--audio-format",
                         "--embed-thumbnail", "--cookies-from-browser", "--proxy"):
                self.assertNotIn(flag, argv)
            for token in argv:
                self.assertNotIn("bestaudio/best", token)
                self.assertNotIn("bestvideo", token)
            self.assertEqual(argv[-1], f"https://www.youtube.com/watch?v={VIDEO_ID}")
            self.assertTrue(engine_state["exists"])
            self.assertEqual(engine_state["kwargs"], {"language": "en", "task": "transcribe"})
            self.assertNotIn("translate", engine_state["kwargs"].values())
            self.assertTrue(str(engine_state["path"]).endswith("audio.m4a"))
            for call in calls:
                env = call["env"]
                for key in env:
                    self.assertNotIn("PROXY", key.upper())
                    self.assertNotIn("COOKIE", key.upper())
                self.assertFalse(call["cwd"].exists())
                self.assertFalse(Path(env["HOME"]).exists())
            audio_scratch = audio_call["cwd"].parent
            self.assertFalse(audio_scratch.exists())
            self.assertTrue(keep.exists())
            self.assertFalse(list(root.glob(".acquire-*")))
            self.assertFalse(list(root.rglob(".pending-*")))
            record = vt.read_record(root / VIDEO_ID / "en" / "captions.json")
            self.assertIs(record["isGenerated"], False)
            self.assertFalse(record["complete"])
            self.assertEqual(record["completeness"], "unknown")
            self.assertEqual(record["snippets"], [
                {"start": 0.25, "duration": 1.5, "text": "Synthetic local speech."},
                {"start": 2.0, "duration": 1.5, "text": "Second local segment."},
            ])
            provenance = record["provenance"]
            self.assertEqual(provenance["kind"], "local-asr-transcription")
            self.assertEqual(provenance["origin"], "local-asr")
            self.assertEqual(provenance["method"], "local-asr")
            self.assertEqual(provenance["engine"], "faster-whisper")
            self.assertEqual(provenance["task"], "transcribe")
            self.assertEqual(provenance["languageCode"], "en")
            self.assertEqual(provenance["modelName"], "asr-model")
            self.assertRegex(provenance["modelDigest"], r"^[0-9a-f]{64}$")
            self.assertEqual(provenance["audioSha256"], hashlib.sha256(audio_bytes).hexdigest())
            self.assertEqual(provenance["audioBytes"], len(audio_bytes))
            self.assertNotIn(str(root), json.dumps(provenance))
            markdown = (root / VIDEO_ID / "en" / "transcript.md").read_text(encoding="utf-8")
            self.assertIn("local ASR transcription (not native captions)", markdown)
            self.assertNotIn("manual captions", markdown)
            self.assertEqual(result["provenance"], provenance)
            second = vt.acquire_transcript(
                root, VIDEO_ID, languages=("en",), allow_audio_download=True,
                local_asr_model=model, deps=deps)
            self.assertEqual(second["status"], "cached")
            self.assertEqual(len(calls), 3)

    def test_acquire_local_asr_missing_package_and_invalid_model_never_download(self):
        def empty_model(root):
            path = root / "empty-model"
            path.mkdir()
            return path

        def file_model(root):
            path = root / "model-file"
            path.write_bytes(b"not a directory")
            return path

        def symlink_model(root):
            real = model_directory(root, "real-model")
            link = root / "linked-model"
            link.symlink_to(real, target_is_directory=True)
            return link

        def symlink_entry_model(root):
            model = model_directory(root, "entry-model")
            outside = root / "outside-model.bin"
            outside.write_bytes(b"outside")
            (model / "linked.bin").symlink_to(outside)
            return model

        cases = (
            ("missing directory", lambda root: root / "missing-model"),
            ("empty directory", empty_model),
            ("file path", file_model),
            ("symlink directory", symlink_model),
            ("symlink entry", symlink_entry_model),
            ("empty value", lambda root: ""),
        )
        for name, setup in cases:
            with self.subTest(case=name), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                model = setup(root)
                calls = []
                deps = vt.AcquireDeps(
                    caption_fetcher=no_captions_fetcher,
                    which=which_mapping({"yt-dlp": "/opt/bin/yt-dlp"}),
                    runner=tool_runner(calls, lambda argv, cwd, env: ToolResult(
                        1, stderr="There are no subtitles for the requested languages")),
                    asr_engine_factory=forbidden_call)
                result = vt.acquire_transcript(
                    root, VIDEO_ID, languages=("en",), allow_audio_download=True,
                    local_asr_model=model, deps=deps)
                self.assertEqual(result["reason"], "INVALID_INPUT")
                self.assertEqual(result["error"]["stage"], "audio-asr")
                self.assertEqual(result["nextAction"]["kind"], "manual-browser-transcript-fallback")
                self.assertEqual(len(calls), 2)
                self.assertEqual(result["attempts"][-1]["method"], "local-asr")
                self.assertEqual(result["attempts"][-1]["outcome"], "invalid-input")
                for call in calls:
                    self.assertNotIn("-f", call["argv"])
                self.assertFalse(list(root.glob(".acquire-*")))
                self.assertFalse(list(root.glob("*/*/captions.json")))
                if name == "symlink entry":
                    self.assertTrue((root / "outside-model.bin").exists())
                if name == "symlink directory":
                    self.assertTrue((root / "real-model" / "model.bin").exists())
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            model = model_directory(root)
            calls = []
            deps = vt.AcquireDeps(
                caption_fetcher=no_captions_fetcher,
                which=which_mapping({"yt-dlp": "/opt/bin/yt-dlp"}),
                runner=tool_runner(calls, lambda argv, cwd, env: ToolResult(
                    1, stderr="There are no subtitles for the requested languages")),
                asr_engine_factory=raising(ModuleNotFoundError("No module named faster_whisper")))
            result = vt.acquire_transcript(
                root, VIDEO_ID, languages=("en",), allow_audio_download=True,
                local_asr_model=model, deps=deps)
            self.assertEqual(result["reason"], "MISSING_TOOL")
            self.assertEqual(result["error"]["stage"], "audio-asr")
            self.assertEqual(result["nextAction"]["kind"], "manual-browser-transcript-fallback")
            self.assertEqual(len(calls), 2)
            self.assertEqual(result["attempts"][-1]["outcome"], "missing-tool")
            for call in calls:
                self.assertNotIn("-f", call["argv"])
            self.assertFalse(list(root.glob(".acquire-*")))
            self.assertFalse(list(root.glob("*/*/captions.json")))

    def test_acquire_audio_asr_failure_validation_bounds_timeout_and_rollback_cleanup(self):
        def segment(start, end, text):
            return SimpleNamespace(start=start, end=end, text=text)

        valid_segments = [segment(0.0, 1.0, "One."), segment(1.5, 2.5, "Two.")]
        scenarios = {
            "transcribe error": {
                "factory": lambda model: FakeAsrEngine(raising(RuntimeError("engine failed"))),
                "reason": "TRANSIENT_FAILURE",
            },
            "engine value error": {
                "factory": lambda model: FakeAsrEngine(raising(ValueError("bad input"))),
                "reason": "INVALID_INPUT",
            },
            "language mismatch": {
                "factory": lambda model: FakeAsrEngine(
                    lambda audio, kwargs: ([segment(0.0, 1.0, "One.")], SimpleNamespace(language="fr"))),
                "reason": "INVALID_INPUT",
            },
            "invalid timestamps": {
                "factory": lambda model: FakeAsrEngine(
                    lambda audio, kwargs: ([segment(float("nan"), 1.0, "One.")], SimpleNamespace(language="en"))),
                "reason": "INVALID_INPUT",
            },
            "nonmonotonic segments": {
                "factory": lambda model: FakeAsrEngine(
                    lambda audio, kwargs: ([segment(1.0, 2.0, "One."), segment(0.5, 1.5, "Two.")],
                                           SimpleNamespace(language="en"))),
                "reason": "INVALID_INPUT",
            },
            "empty segment": {
                "factory": lambda model: FakeAsrEngine(
                    lambda audio, kwargs: ([segment(0.0, 1.0, "   ")], SimpleNamespace(language="en"))),
                "reason": "INVALID_INPUT",
            },
            "asr timeout": {
                "factory": lambda model: FakeAsrEngine(
                    lambda audio, kwargs: (iter(valid_segments), SimpleNamespace(language="en"))),
                "reason": "TRANSIENT_FAILURE",
                "clock": StepClock([0.0, 0.0, 100.0]),
                "asr_timeout": 1,
            },
            "audio size bound": {
                "factory": lambda model: FakeAsrEngine(
                    lambda audio, kwargs: (valid_segments, SimpleNamespace(language="en"))),
                "reason": "INVALID_INPUT",
                "audio_bytes": b"0123456789",
                "max_audio": 4,
            },
            "segment bound": {
                "factory": lambda model: FakeAsrEngine(
                    lambda audio, kwargs: (valid_segments, SimpleNamespace(language="en"))),
                "reason": "INVALID_INPUT",
                "max_segments": 1,
            },
            "publish conflict rollback": {
                "factory": lambda model: FakeAsrEngine(
                    lambda audio, kwargs: (valid_segments, SimpleNamespace(language="en"))),
                "reason": "INVALID_INPUT",
                "preexisting": True,
            },
        }
        for name, options in scenarios.items():
            with self.subTest(case=name), tempfile.TemporaryDirectory() as tmp, \
                    patch.object(vt, "fetch_video_metadata", side_effect=AssertionError("metadata forbidden")):
                root = Path(tmp)
                keep = root / "keep.txt"
                keep.write_text("keep", encoding="utf-8")
                model = model_directory(root)
                existing_path = root / VIDEO_ID / "en" / "captions.json"
                existing_bytes = None
                if options.get("preexisting"):
                    existing_path.parent.mkdir(parents=True)
                    conflicting = archive_record(snippets=[
                        {"start": 9.0, "duration": 1.0, "text": "Different cached transcript."}])
                    existing_bytes = (json.dumps(conflicting, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
                    existing_path.write_bytes(existing_bytes)
                calls = []
                audio_bytes = options.get("audio_bytes", b"synthetic-audio-bytes")

                def handler(argv, cwd, env, audio_bytes=audio_bytes):
                    if "-f" in argv:
                        (cwd / "audio.m4a").write_bytes(audio_bytes)
                        return ToolResult(0)
                    return ToolResult(1, stderr="There are no subtitles for the requested languages")

                deps = vt.AcquireDeps(
                    caption_fetcher=no_captions_fetcher,
                    which=which_mapping({"yt-dlp": "/opt/bin/yt-dlp", "ffmpeg": "/opt/bin/ffmpeg"}),
                    runner=tool_runner(calls, handler),
                    asr_engine_factory=options["factory"],
                    clock_monotonic=options.get("clock"),
                    asr_timeout=options.get("asr_timeout"))
                with contextlib.ExitStack() as stack:
                    if options.get("max_audio") is not None:
                        stack.enter_context(patch.object(vt, "MAX_AUDIO_BYTES", options["max_audio"]))
                    if options.get("max_segments") is not None:
                        stack.enter_context(patch.object(vt, "MAX_SNIPPETS", options["max_segments"]))
                    if options.get("preexisting"):
                        stack.enter_context(patch.object(vt, "_lookup_cached", return_value=None))
                    result = vt.acquire_transcript(
                        root, VIDEO_ID, languages=("en",), allow_audio_download=True,
                        local_asr_model=model, deps=deps)
                self.assertEqual(result["status"], "failed")
                self.assertEqual(result["reason"], options["reason"])
                self.assertEqual(result["error"]["stage"], "audio-asr")
                self.assertEqual(result["nextAction"]["kind"], "manual-browser-transcript-fallback")
                audio_calls = [call for call in calls if "-f" in call["argv"]]
                self.assertEqual(len(audio_calls), 1)
                if name == "audio size bound":
                    self.assertEqual(result["attempts"][-1]["method"], "yt-dlp-audio-only")
                    self.assertEqual(result["attempts"][-1]["outcome"], "invalid-input")
                else:
                    self.assertEqual(result["attempts"][-2]["method"], "yt-dlp-audio-only")
                    self.assertEqual(result["attempts"][-1]["method"], "local-asr")
                for call in calls:
                    env = call["env"]
                    self.assertFalse(call["cwd"].exists())
                    self.assertFalse(Path(env["HOME"]).exists())
                self.assertTrue(keep.exists())
                self.assertFalse(list(root.glob(".acquire-*")))
                self.assertFalse(list(root.rglob(".pending-*")))
                if options.get("preexisting"):
                    self.assertEqual(existing_path.read_bytes(), existing_bytes)
                else:
                    self.assertFalse(list(root.glob("*/*/captions.json")))

    def test_faster_whisper_loader_is_lazy_local_only_cpu_int8_without_download(self):
        with tempfile.TemporaryDirectory() as tmp:
            model = model_directory(Path(tmp))
            instances = []

            class FakeWhisperModel:
                def __init__(self, model_path, **kwargs):
                    self.model_path = model_path
                    self.kwargs = kwargs
                    instances.append(self)

            fake_module = types.ModuleType("faster_whisper")
            fake_module.WhisperModel = FakeWhisperModel
            with patch.dict(sys.modules, {"faster_whisper": fake_module}):
                engine = vt._load_faster_whisper_engine(model)
            self.assertIsInstance(engine, FakeWhisperModel)
            self.assertEqual(len(instances), 1)
            self.assertEqual(instances[0].model_path, str(model))
            kwargs = instances[0].kwargs
            self.assertEqual(kwargs["device"], "cpu")
            self.assertEqual(kwargs["compute_type"], "int8")
            self.assertIs(kwargs["local_files_only"], True)
            self.assertEqual(kwargs["num_workers"], 1)
            self.assertTrue(1 <= kwargs["cpu_threads"] <= 4)
            with patch.dict(sys.modules, {"faster_whisper": None}):
                with self.assertRaises((ImportError, ModuleNotFoundError)):
                    vt._load_faster_whisper_engine(model)
            with patch.dict(sys.modules, {"faster_whisper": None}), tempfile.TemporaryDirectory() as store_tmp:
                deps = vt.AcquireDeps(
                    caption_fetcher=lambda video_id, languages: transcript_fixture(generated=False),
                    which=forbidden_call, runner=forbidden_call)
                result = vt.acquire_transcript(
                    Path(store_tmp), VIDEO_ID, languages=("en",), deps=deps)
                self.assertEqual(result["status"], "saved")
                self.assertEqual(result["provenance"]["kind"], "native-manual-captions")

    def test_acquire_invalid_cache_publication_conflict_and_concurrent_reuse(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / VIDEO_ID / "en"
            target.mkdir(parents=True)
            invalid = archive_record(snippets=[
                {"start": 1.0, "duration": 1.0, "text": "One."},
                {"start": 1.0, "duration": 1.0, "text": "Duplicate."},
            ])
            path = target / "captions.json"
            original = json.dumps(invalid, ensure_ascii=False, indent=2) + "\n"
            path.write_text(original, encoding="utf-8")
            deps = vt.AcquireDeps(
                caption_fetcher=forbidden_call, which=forbidden_call,
                runner=forbidden_call, asr_engine_factory=forbidden_call)
            result = vt.acquire_transcript(root, VIDEO_ID, languages=("en",), deps=deps)
            self.assertEqual(result["reason"], "INVALID_INPUT")
            self.assertEqual(result["error"]["stage"], "cache")
            self.assertEqual(result["attempts"], [{
                "stage": "cache", "method": "cache", "outcome": "invalid-input",
                "detail": "Cached caption record is invalid; refusing to overwrite.",
            }])
            self.assertEqual(result["nextAction"]["kind"], "fix-input")
            self.assertEqual(path.read_text(encoding="utf-8"), original)
            self.assertFalse((root / ".locks").exists())
            self.assertFalse(list(root.glob(".acquire-*")))
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / VIDEO_ID / "en"
            target.mkdir(parents=True)
            existing = archive_record(languageCode="fr", language="French")
            path = target / "captions.json"
            original = json.dumps(existing, ensure_ascii=False, indent=2) + "\n"
            path.write_text(original, encoding="utf-8")
            deps = vt.AcquireDeps(
                caption_fetcher=forbidden_call,
                which=forbidden_call, runner=forbidden_call,
                asr_engine_factory=forbidden_call)
            result = vt.acquire_transcript(root, VIDEO_ID, languages=("en",), deps=deps)
            self.assertEqual(result["reason"], "INVALID_INPUT")
            self.assertEqual(result["error"]["stage"], "cache")
            self.assertEqual(result["attempts"][0]["outcome"], "invalid-input")
            self.assertEqual(path.read_text(encoding="utf-8"), original)
            self.assertFalse(list(root.glob(".acquire-*")))
            self.assertFalse(list(root.rglob(".pending-*")))
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            invalid_transcript = Captions([
                SimpleNamespace(start=1.0, duration=1.0, text="One."),
                SimpleNamespace(start=1.0, duration=1.0, text="Duplicate."),
            ])
            invalid_transcript.is_generated = False
            deps = vt.AcquireDeps(
                caption_fetcher=lambda video_id, languages: invalid_transcript,
                which=which_mapping({}), runner=forbidden_call,
                asr_engine_factory=forbidden_call)
            result = vt.acquire_transcript(root, VIDEO_ID, languages=("en",), deps=deps)
            self.assertEqual(result["reason"], "INVALID_INPUT")
            self.assertFalse(list(root.glob("*/*/captions.json")))
            self.assertFalse(list(root.rglob(".pending-*")))
        with tempfile.TemporaryDirectory() as tmp, \
                patch.object(vt, "fetch_video_metadata", side_effect=AssertionError("metadata forbidden")):
            root = Path(tmp)
            counter = {"fetch": 0}

            def fetcher(video_id, languages):
                counter["fetch"] += 1
                return transcript_fixture(generated=False)

            deps = vt.AcquireDeps(
                caption_fetcher=fetcher, which=forbidden_call,
                runner=forbidden_call, asr_engine_factory=forbidden_call)
            with ThreadPoolExecutor(max_workers=2) as pool:
                results = list(pool.map(
                    lambda _: vt.acquire_transcript(root, VIDEO_ID, languages=("en",), deps=deps),
                    range(2)))
            self.assertEqual(sorted(item["status"] for item in results), ["cached", "saved"])
            self.assertEqual(counter["fetch"], 1)
            self.assertEqual(len(list(vt.records(root))), 1)
            self.assertFalse(list(root.glob(".acquire-*")))
            self.assertFalse(list(root.rglob(".pending-*")))

    def test_acquire_cli_machine_readable_success_failure_and_invalid_inputs(self):
        with tempfile.TemporaryDirectory() as tmp, \
                patch.object(vt, "fetch_captions", return_value=transcript_fixture(generated=False)) as fetch, \
                patch.object(vt, "fetch_video_metadata", side_effect=AssertionError("metadata forbidden")):
            out, err = io.StringIO(), io.StringIO()
            with redirect_stdout(out), redirect_stderr(err):
                self.assertEqual(vt.main(["--store", tmp, "acquire", VIDEO_ID, "--language", "en"]), 0)
            payload = json.loads(out.getvalue())
            self.assertEqual(payload["status"], "saved")
            self.assertEqual(payload["provenance"]["kind"], "native-manual-captions")
            self.assertEqual(payload["attempts"][1]["method"], "caption-api")
            self.assertEqual(err.getvalue(), "")
            out2, err2 = io.StringIO(), io.StringIO()
            with redirect_stdout(out2), redirect_stderr(err2):
                self.assertEqual(vt.main(["--store", tmp, "acquire", VIDEO_ID, "--language", "en"]), 0)
            self.assertEqual(json.loads(out2.getvalue())["status"], "cached")
            self.assertEqual(fetch.call_count, 1)
            self.assertEqual(err2.getvalue(), "")
        with tempfile.TemporaryDirectory() as tmp:
            out, err = io.StringIO(), io.StringIO()
            with redirect_stdout(out), redirect_stderr(err):
                self.assertEqual(vt.main(["--store", tmp, "acquire",
                                          "http://youtube.com/watch?v=abcdefghijk"]), 1)
            payload = json.loads(out.getvalue())
            self.assertEqual(payload["status"], "failed")
            self.assertEqual(payload["reason"], "INVALID_INPUT")
            self.assertEqual(payload["nextAction"]["kind"], "fix-input")
            self.assertIn("INVALID_INPUT", err.getvalue())
            self.assertEqual(list(Path(tmp).iterdir()), [])
        with tempfile.TemporaryDirectory() as tmp:
            out, err = io.StringIO(), io.StringIO()
            with redirect_stdout(out), redirect_stderr(err):
                self.assertEqual(vt.main(["--store", tmp, "acquire", VIDEO_ID, "--language", "../en"]), 1)
            payload = json.loads(out.getvalue())
            self.assertEqual(payload["reason"], "INVALID_INPUT")
            self.assertEqual(list(Path(tmp).iterdir()), [])
        with tempfile.TemporaryDirectory() as tmp:
            out, err = io.StringIO(), io.StringIO()
            with redirect_stdout(out), redirect_stderr(err):
                self.assertEqual(vt.main(["--store", tmp, "acquire", VIDEO_ID,
                                          "--language", "en", "--language", "pt"]), 1)
            payload = json.loads(out.getvalue())
            self.assertEqual(payload["reason"], "INVALID_INPUT")
            self.assertIn("repeated", payload["error"]["detail"])
            self.assertEqual(list(Path(tmp).iterdir()), [])
        with tempfile.TemporaryDirectory() as tmp, \
                patch.object(vt, "fetch_captions", side_effect=AssertionError("fetch forbidden")):
            root = Path(tmp)
            model = model_directory(root)
            out, err = io.StringIO(), io.StringIO()
            with redirect_stdout(out), redirect_stderr(err):
                self.assertEqual(vt.main(["--store", str(root / "store"), "acquire", VIDEO_ID,
                                          "--local-asr", str(model)]), 1)
            payload = json.loads(out.getvalue())
            self.assertEqual(payload["reason"], "INVALID_INPUT")
            self.assertEqual(payload["error"]["stage"], "input")
            self.assertFalse((root / "store").exists())
        with tempfile.TemporaryDirectory() as tmp, \
                patch.object(vt, "fetch_captions", side_effect=ValueError(
                    "No captions are available for this video.")), \
                patch.object(vt.shutil, "which", side_effect=lambda name: (
                    "/opt/bin/yt-dlp" if name == "yt-dlp" else None)), \
                patch.object(vt, "_run_subprocess", side_effect=lambda argv, *, cwd, env, timeout: ToolResult(
                    1, stderr="There are no subtitles for the requested languages")):
            out, err = io.StringIO(), io.StringIO()
            with redirect_stdout(out), redirect_stderr(err):
                self.assertEqual(vt.main(["--store", tmp, "acquire", VIDEO_ID, "--language", "en"]), 1)
            payload = json.loads(out.getvalue())
            self.assertEqual(payload["status"], "failed")
            self.assertEqual(payload["reason"], "NO_CAPTIONS")
            self.assertEqual(payload["nextAction"]["kind"], "manual-browser-transcript-fallback")
            self.assertIn("import panel.html", payload["nextAction"]["command"])
            self.assertIn("--language-code en", payload["nextAction"]["command"])
            self.assertIn("Error (NO_CAPTIONS)", err.getvalue())
            self.assertFalse(list(Path(tmp).glob("*/*/captions.json")))
            self.assertFalse(list(Path(tmp).glob(".acquire-*")))

    def test_default_subprocess_runner_is_argv_list_no_shell_bounded_and_times_out(self):
        with tempfile.TemporaryDirectory() as tmp:
            def run_fake(argv=None, *, stdout=b"", stderr=b"", returncode=0, raise_timeout=False):
                created = []

                class FakePopen:
                    def __init__(self, args, **kwargs):
                        self.args = list(args)
                        self.kwargs = dict(kwargs)
                        self.stdout = io.BytesIO(stdout)
                        self.stderr = io.BytesIO(stderr)
                        self.returncode = None
                        self.killed = False
                        self.wait_calls = 0
                        self.wait_timeouts = []
                        created.append(self)

                    def wait(self, timeout=None):
                        self.wait_calls += 1
                        self.wait_timeouts.append(timeout)
                        if raise_timeout and not self.killed and self.wait_calls == 1:
                            raise vt.subprocess.TimeoutExpired(cmd=self.args, timeout=timeout)
                        if self.killed:
                            self.returncode = -9
                        elif self.returncode is None:
                            self.returncode = returncode
                        return self.returncode

                    def kill(self):
                        self.killed = True
                        self.returncode = -9

                with patch.object(vt.subprocess, "Popen", FakePopen):
                    result = vt._run_subprocess(
                        argv or ["/fake/tool", "--opt"], cwd=Path(tmp),
                        env={"PATH": "/bin"}, timeout=2)
                return result, created[0]

            result, child = run_fake(stdout=b"hello", stderr=b"err")
            self.assertEqual(result.returncode, 0)
            self.assertEqual(result.stdout, "hello")
            self.assertEqual(result.stderr, "err")
            self.assertFalse(result.outputExceeded)
            self.assertFalse(result.timedOut)
            self.assertEqual(child.args, ["/fake/tool", "--opt"])
            self.assertEqual(child.kwargs["cwd"], tmp)
            self.assertEqual(child.kwargs["env"], {"PATH": "/bin"})
            self.assertIs(child.kwargs["shell"], False)
            self.assertIs(child.kwargs["stdin"], vt.subprocess.DEVNULL)
            self.assertEqual(child.wait_timeouts[0], 2)
            with patch.object(vt, "MAX_TOOL_OUTPUT_BYTES", 4):
                bounded, bounded_child = run_fake(stdout=b"abcdefgh", stderr=b"ijk")
            self.assertTrue(bounded.outputExceeded)
            self.assertEqual(bounded.stdout, "abcd")
            self.assertEqual(bounded.stderr, "ijk")
            self.assertIs(bounded_child.kwargs["shell"], False)
            timed, killed_child = run_fake(raise_timeout=True, stdout=b"x")
            self.assertTrue(timed.timedOut)
            self.assertTrue(killed_child.killed)
            self.assertEqual(timed.returncode, -9)
            with patch.object(vt.subprocess, "Popen", side_effect=AssertionError("Popen forbidden")):
                with self.assertRaises(ValueError):
                    vt._run_subprocess([], cwd=Path(tmp), env={}, timeout=1)
                with self.assertRaises(ValueError):
                    vt._run_subprocess(["/bin/true", 5], cwd=Path(tmp), env={}, timeout=1)


    def test_access_restriction_classifier_contextual_false_positives_and_false_negatives(self):
        benign = (
            "abc403defgh", ".acquire-a403b", "abc401xyz", "x403", "4030", "451x",
            "a_403_defgh", "logs/run-403.txt", ".acquire-403-x", "run-403.txt",
            "/tmp/error-403.log", "error-403.log", "error-403-x",
            "403", "401", "429", "451",
            "country", "region", "blocked", "permission", "Permission denied",
            "PermissionError: permission denied", "network unavailable",
            "no captions are available for this video", "private key rotation",
            "member count", "channel guidelines",
        )
        for value in benign:
            with self.subTest(benign=value):
                self.assertFalse(vt._is_access_restriction_text(value))
                self.assertFalse(vt._is_access_restriction(RuntimeError(value)))
        self.assertFalse(vt._is_access_restriction(PermissionError("Permission denied")))
        explicit = (
            "HTTP 401 Unauthorized", "403 Forbidden", "HTTP 407", "429 Too Many Requests",
            "451 Unavailable For Legal Reasons", "redirect blocked", "consent.youtube.com",
            "captcha challenge", "verify you are human", "not a bot", "sign in required",
            "login required", "authentication required", "paywall", "subscription required",
            "members-only content", "This video is private.", "private video",
            "available to this channel's members", "members of this channel", "channel members",
            "age-restricted", "geo blocked", "region lock", "DRM protected",
            "protected content", "rate limit exceeded", "too many requests",
            "access restricted", "access denied", "forbidden", "unauthorized",
            "IP blocked", "IP is blocking", "requests are blocking", "request blocked",
            "account has been blocked", "source blocking", "account blocked", "source blocked",
            "not available in your country", "unavailable for legal reasons",
            "YouTube is blocking requests from your IP.", "YouTube is blocking your request.",
            "RequestBlocked", "RequestBlockedError", "IpBlocked", "IpBlockedError",
            "This video is blocked in your country", "blocked in this country",
            "blocked in your country",
            "unavailable in your region", "not available in this region",
            "blocked in your region", "redirecting", "Redirecting to consent",
            "HTTP 429", "HTTP Error 403", "HTTP: 429", "HTTP-403", "status 403",
            "status_code=403", "error-451", "response: 407", "code 429",
            "403 - Forbidden", "401: Unauthorized", "451 Unavailable For Legal Reasons",
        )
        for value in explicit:
            with self.subTest(explicit=value):
                self.assertTrue(vt._is_access_restriction_text(value))
                self.assertTrue(vt._is_access_restriction(RuntimeError(value)))
        for value in ("This video is private.", "available to this channel's members",
                      "members of this channel", "channel members",
                      "YouTube is blocking requests from your IP.",
                      "YouTube is blocking your request.", "RequestBlocked",
                      "This video is blocked in your country", "blocked in this country"):
            with self.subTest(false_negative=value), tempfile.TemporaryDirectory() as tmp:
                calls = []
                which_calls = []

                def fetcher(video_id, languages, value=value):
                    raise RuntimeError(value)

                deps = vt.AcquireDeps(
                    caption_fetcher=fetcher,
                    which=which_mapping({"yt-dlp": "/opt/bin/yt-dlp"}, which_calls),
                    runner=tool_runner(calls, forbidden_call),
                    asr_engine_factory=forbidden_call)
                result = vt.acquire_transcript(Path(tmp), VIDEO_ID, languages=("en",), deps=deps)
                self.assertEqual(result["reason"], "BLOCKED")
                self.assertEqual(result["nextAction"]["kind"], "stop")
                self.assertEqual(calls, [])
                self.assertEqual(which_calls, [])
                self.assertEqual(result["attempts"][-1]["outcome"], "blocked")
        with tempfile.TemporaryDirectory() as tmp:
            calls = []
            which_calls = []

            def benign_fetcher(video_id, languages):
                raise RuntimeError("abc403defgh .acquire-a403b country blocked permission")

            deps = vt.AcquireDeps(
                caption_fetcher=benign_fetcher, which=which_mapping({}, which_calls),
                runner=tool_runner(calls, forbidden_call), asr_engine_factory=forbidden_call)
            result = vt.acquire_transcript(Path(tmp), VIDEO_ID, languages=("en",), deps=deps)
            self.assertNotEqual(result["reason"], "BLOCKED")
            self.assertEqual(result["reason"], "TRANSIENT_FAILURE")
            self.assertEqual(result["attempts"][1]["method"], "caption-api")
            self.assertEqual(result["attempts"][1]["outcome"], "transient-failure")
            self.assertEqual(which_calls, ["yt-dlp"])
            self.assertEqual(calls, [])

    def test_acquire_audio_and_asr_restrictions_are_terminal_blocked(self):
        for marker in ("This video is private.", "available to this channel's members",
                       "members of this channel", "channel members", "429 Too Many Requests",
                       "YouTube is blocking your request.", "RequestBlocked",
                       "This video is blocked in your country"):
            with self.subTest(stage="audio", marker=marker), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                model = model_directory(root)
                calls = []

                def audio_handler(argv, cwd, env, marker=marker):
                    return ToolResult(1, stderr=marker)

                def child_handler(argv, cwd, env):
                    if argv[5] == "probe":
                        return ToolResult(0, stdout=json.dumps({"ok": True}) + "\n")
                    raise AssertionError("transcribe must not run after audio restriction")

                deps = vt.AcquireDeps(
                    caption_fetcher=no_captions_fetcher,
                    which=which_mapping({"yt-dlp": "/opt/bin/yt-dlp", "ffmpeg": "/opt/bin/ffmpeg"}),
                    runner=structured_tool_runner(
                        calls, child_handler=child_handler, audio_handler=audio_handler))
                result = vt.acquire_transcript(
                    root, VIDEO_ID, languages=("en",), allow_audio_download=True,
                    local_asr_model=model, deps=deps)
                self.assertEqual(result["reason"], "BLOCKED")
                self.assertEqual(result["error"]["stage"], "audio-asr")
                self.assertEqual(result["nextAction"]["kind"], "stop")
                self.assertNotIn("manual-browser-transcript-fallback", json.dumps(result))
                self.assertEqual(result["attempts"][-1]["method"], "yt-dlp-audio-only")
                self.assertEqual(result["attempts"][-1]["outcome"], "blocked")
                self.assertEqual(len([call for call in calls if "-f" in call["argv"]]), 1)
                self.assertFalse(any(call["argv"][0] == sys.executable and call["argv"][5] == "transcribe"
                                     for call in calls))
                self.assertFalse(list(root.glob(".acquire-*")))
                self.assertFalse(list(root.glob("*/*/captions.json")))
        for marker in ("This video is private.", "members of this channel"):
            with self.subTest(stage="asr-engine", marker=marker), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                model = model_directory(root)
                calls = []
                deps = vt.AcquireDeps(
                    caption_fetcher=no_captions_fetcher,
                    which=which_mapping({"yt-dlp": "/opt/bin/yt-dlp"}),
                    runner=structured_tool_runner(calls),
                    asr_engine_factory=lambda path, marker=marker: FakeAsrEngine(raising(RuntimeError(marker))))
                result = vt.acquire_transcript(
                    root, VIDEO_ID, languages=("en",), allow_audio_download=True,
                    local_asr_model=model, deps=deps)
                self.assertEqual(result["reason"], "BLOCKED")
                self.assertEqual(result["error"]["stage"], "audio-asr")
                self.assertEqual(result["nextAction"]["kind"], "stop")
                self.assertEqual(result["attempts"][-1]["method"], "local-asr")
                self.assertEqual(result["attempts"][-1]["outcome"], "blocked")
                self.assertEqual(len([call for call in calls if "-f" in call["argv"]]), 1)
                self.assertFalse(list(root.glob(".acquire-*")))
                self.assertFalse(list(root.glob("*/*/captions.json")))
        for marker in ("This video is private.", "channel members"):
            with self.subTest(stage="asr-factory", marker=marker), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                model = model_directory(root)
                calls = []
                deps = vt.AcquireDeps(
                    caption_fetcher=no_captions_fetcher,
                    which=which_mapping({"yt-dlp": "/opt/bin/yt-dlp"}),
                    runner=structured_tool_runner(calls),
                    asr_engine_factory=raising(RuntimeError(marker)))
                result = vt.acquire_transcript(
                    root, VIDEO_ID, languages=("en",), allow_audio_download=True,
                    local_asr_model=model, deps=deps)
                self.assertEqual(result["reason"], "BLOCKED")
                self.assertEqual(result["nextAction"]["kind"], "stop")
                self.assertEqual(len([call for call in calls if "-f" in call["argv"]]), 0)
                self.assertFalse(list(root.glob("*/*/captions.json")))

    def test_subtitle_filename_requires_matching_language_component(self):
        true_cases = ("subtitles.en.srt", f"{VIDEO_ID}.en.srt", "subtitles.en-US.srt")
        false_cases = ("subtitles.srt", f"{VIDEO_ID}.srt", f"subtitles.{VIDEO_ID}.srt",
                       "subtitles.de.srt", "subtitles.en.srt.srtx")
        for name in true_cases:
            with self.subTest(true=name):
                self.assertTrue(vt._subtitle_filename_language_ok(Path(name), VIDEO_ID, "en"))
        for name in false_cases:
            with self.subTest(false=name):
                if name == "subtitles.en.srt.srtx":
                    # Non-SRT extensions are rejected by the file selection stage, not this helper.
                    continue
                self.assertFalse(vt._subtitle_filename_language_ok(Path(name), VIDEO_ID, "en"))

    def test_acquire_cache_exact_original_language_multiple_languages_and_malformed_cache(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            later = root / VIDEO_ID / "pt"
            later.mkdir(parents=True)
            (later / "captions.json").write_text(
                json.dumps(archive_record(languageCode="pt", language="Portuguese")), encoding="utf-8")
            seen = []

            def fetcher(video_id, languages):
                seen.append(tuple(languages))
                return transcript_fixture(generated=False)

            deps = vt.AcquireDeps(
                caption_fetcher=fetcher, which=forbidden_call,
                runner=forbidden_call, asr_engine_factory=forbidden_call)
            result = vt.acquire_transcript(root, VIDEO_ID, languages=("en",), deps=deps)
            self.assertEqual(result["status"], "saved")
            self.assertEqual(seen, [("en",)])
            self.assertNotIn("hit", [item["outcome"] for item in result["attempts"]])
            self.assertEqual(vt.read_record(root / VIDEO_ID / "pt" / "captions.json")["languageCode"], "pt")
            self.assertEqual(vt.read_record(root / VIDEO_ID / "en" / "captions.json")["languageCode"], "en")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            later = root / VIDEO_ID / "pt"
            later.mkdir(parents=True)
            (later / "captions.json").write_text(
                json.dumps(archive_record(languageCode="pt", language="Portuguese")), encoding="utf-8")
            seen = []
            deps = vt.AcquireDeps(
                caption_fetcher=lambda video_id, languages: (
                    seen.append(tuple(languages)), transcript_fixture(generated=False))[1],
                which=forbidden_call, runner=forbidden_call, asr_engine_factory=forbidden_call)
            result = vt.acquire_transcript(root, VIDEO_ID, deps=deps)
            self.assertEqual(result["status"], "saved")
            self.assertEqual(seen, [("en",)])
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            deps = vt.AcquireDeps(
                caption_fetcher=forbidden_call, which=forbidden_call,
                runner=forbidden_call, asr_engine_factory=forbidden_call)
            result = vt.acquire_transcript(root, VIDEO_ID, languages=("en", "pt"), deps=deps)
            self.assertEqual(result["reason"], "INVALID_INPUT")
            self.assertEqual(result["error"]["stage"], "input")
            self.assertIn("repeated", result["error"]["detail"])
            self.assertEqual(result["attempts"], [])
            self.assertFalse((root / VIDEO_ID).exists())
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            seen = []
            deps = vt.AcquireDeps(
                caption_fetcher=lambda video_id, languages: (
                    seen.append(tuple(languages)),
                    transcript_fixture(generated=False, language_code="fr", language="French"))[1],
                which=which_mapping({}), runner=forbidden_call, asr_engine_factory=forbidden_call)
            result = vt.acquire_transcript(root, VIDEO_ID, languages=("en",), deps=deps)
            self.assertEqual(seen, [("en",)])
            self.assertEqual(result["reason"], "MISSING_TOOL")
            self.assertEqual(result["attempts"][1]["method"], "caption-api")
            self.assertEqual(result["attempts"][1]["outcome"], "no-captions")
            self.assertIn("original language", result["attempts"][1]["detail"])
            self.assertFalse(list(root.glob("*/*/captions.json")))
        cache_cases = {
            "invalid json": lambda target, root: (target / "captions.json").write_text("{bad", encoding="utf-8"),
            "identity mismatch": lambda target, root: (target / "captions.json").write_text(
                json.dumps(archive_record(languageCode="fr", language="French")), encoding="utf-8"),
            "contradictory complete true partial": lambda target, root: (target / "captions.json").write_text(
                json.dumps(archive_record(complete=True, completeness="partial")), encoding="utf-8"),
            "contradictory complete false complete": lambda target, root: (target / "captions.json").write_text(
                json.dumps(archive_record(complete=False, completeness="complete")), encoding="utf-8"),
            "contradictory complete true missing": lambda target, root: (target / "captions.json").write_text(
                json.dumps({key: value for key, value in archive_record(complete=True).items()
                            if key != "completeness"}), encoding="utf-8"),
            "symlink record": lambda target, root: (
                (root / "outside-caption.json").write_text(json.dumps(archive_record()), encoding="utf-8"),
                (target / "captions.json").symlink_to(root / "outside-caption.json")),
        }
        for name, setup in cache_cases.items():
            with self.subTest(cache_case=name), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                target = root / VIDEO_ID / "en"
                target.mkdir(parents=True)
                setup(target, root)
                before = {p.name: p.read_bytes() for p in target.iterdir() if p.is_file() and not p.is_symlink()}
                outside = (root / "outside-caption.json").read_bytes() if (root / "outside-caption.json").exists() else None
                deps = vt.AcquireDeps(
                    caption_fetcher=forbidden_call, which=forbidden_call,
                    runner=forbidden_call, asr_engine_factory=forbidden_call)
                result = vt.acquire_transcript(root, VIDEO_ID, languages=("en",), deps=deps)
                self.assertEqual(result["reason"], "INVALID_INPUT")
                self.assertEqual(result["error"]["stage"], "cache")
                self.assertEqual(result["attempts"][0]["outcome"], "invalid-input")
                self.assertEqual(result["nextAction"]["kind"], "fix-input")
                if (target / "captions.json").is_symlink():
                    self.assertTrue((target / "captions.json").is_symlink())
                    self.assertEqual((root / "outside-caption.json").read_bytes(), outside)
                else:
                    for file_name, data in before.items():
                        self.assertEqual((target / file_name).read_bytes(), data)
                self.assertFalse((root / ".locks").exists())
                self.assertFalse(list(root.glob(".acquire-*")))
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            outside_dir = root / "outside-language"
            outside_dir.mkdir()
            (outside_dir / "captions.json").write_text(json.dumps(archive_record()), encoding="utf-8")
            (root / VIDEO_ID).mkdir()
            (root / VIDEO_ID / "en").symlink_to(outside_dir, target_is_directory=True)
            deps = vt.AcquireDeps(
                caption_fetcher=forbidden_call, which=forbidden_call,
                runner=forbidden_call, asr_engine_factory=forbidden_call)
            result = vt.acquire_transcript(root, VIDEO_ID, languages=("en",), deps=deps)
            self.assertEqual(result["reason"], "INVALID_INPUT")
            self.assertEqual(result["error"]["stage"], "cache")
            self.assertTrue((outside_dir / "captions.json").exists())

    def test_acquire_malformed_caption_fields_map_invalid_input_and_skip_ytdlp(self):
        def transcript_with(item, **overrides):
            transcript = Captions([item] if not isinstance(item, list) else item)
            transcript.is_generated = False
            transcript.language_code = "en"
            transcript.language = "English"
            transcript.video_id = VIDEO_ID
            for key, value in overrides.items():
                if value is None and key == "delete":
                    continue
                setattr(transcript, key, value)
            return transcript

        class MissingLanguageTranscript(list):
            video_id = VIDEO_ID
            language = "English"
            is_generated = False

        missing_language = MissingLanguageTranscript(
            [SimpleNamespace(start=1.0, duration=1.0, text="x")])
        cases = {
            "missing text": transcript_with(SimpleNamespace(start=1.0, duration=1.0)),
            "none text": transcript_with(SimpleNamespace(start=1.0, duration=1.0, text=None)),
            "numeric text": transcript_with(SimpleNamespace(start=1.0, duration=1.0, text=12)),
            "bad start": transcript_with(SimpleNamespace(start="1.0", duration=1.0, text="x")),
            "bool start": transcript_with(SimpleNamespace(start=True, duration=1.0, text="x")),
            "bad duration": transcript_with(SimpleNamespace(start=1.0, duration=None, text="x")),
            "negative duration": transcript_with(SimpleNamespace(start=1.0, duration=-1.0, text="x")),
            "invalid generated": transcript_with(
                SimpleNamespace(start=1.0, duration=1.0, text="x"), is_generated="yes"),
            "invalid language": transcript_with(
                SimpleNamespace(start=1.0, duration=1.0, text="x"), language=None),
            "missing language_code": missing_language,
            "none language_code": transcript_with(
                SimpleNamespace(start=1.0, duration=1.0, text="x"), language_code=None),
            "list language_code": transcript_with(
                SimpleNamespace(start=1.0, duration=1.0, text="x"), language_code=["en"]),
            "numeric language_code": transcript_with(
                SimpleNamespace(start=1.0, duration=1.0, text="x"), language_code=12),
            "malformed language_code": transcript_with(
                SimpleNamespace(start=1.0, duration=1.0, text="x"), language_code="../en"),
        }
        for name, transcript in cases.items():
            with self.subTest(case=name), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                deps = vt.AcquireDeps(
                    caption_fetcher=lambda video_id, languages, transcript=transcript: transcript,
                    which=forbidden_call, runner=forbidden_call, asr_engine_factory=forbidden_call)
                result = vt.acquire_transcript(root, VIDEO_ID, languages=("en",), deps=deps)
                self.assertEqual(result["reason"], "INVALID_INPUT")
                self.assertEqual(result["error"]["stage"], "native-captions")
                self.assertEqual(result["attempts"][1]["method"], "caption-api")
                self.assertEqual(result["attempts"][1]["outcome"], "invalid-input")
                self.assertEqual(result["nextAction"]["kind"], "manual-browser-transcript-fallback")
                self.assertIn("--language-code en", result["nextAction"]["command"])
                self.assertFalse(list(root.glob("*/*/captions.json")))
                self.assertFalse(list(root.glob(".acquire-*")))
                self.assertFalse(list(root.rglob(".pending-*")))

    def test_acquire_browser_handoff_includes_requested_original_language(self):
        with tempfile.TemporaryDirectory() as tmp:
            calls = []
            deps = vt.AcquireDeps(
                caption_fetcher=no_captions_fetcher,
                which=which_mapping({"yt-dlp": "/opt/bin/yt-dlp"}),
                runner=structured_tool_runner(calls), asr_engine_factory=forbidden_call)
            result = vt.acquire_transcript(Path(tmp), VIDEO_ID, languages=("pt-BR",), deps=deps)
            self.assertEqual(result["reason"], "NO_CAPTIONS")
            self.assertEqual(result["nextAction"]["kind"], "manual-browser-transcript-fallback")
            self.assertIn(f"--video {VIDEO_ID}", result["nextAction"]["command"])
            self.assertIn("--language-code pt-BR", result["nextAction"]["command"])

    def test_acquire_audio_ffprobe_rejects_video_and_attached_picture_and_absent_behavior(self):
        ffprobe_payloads = {
            "video stream": {"streams": [{"codec_type": "audio"}, {"codec_type": "video"}]},
            "attached picture": {"streams": [
                {"codec_type": "audio"}, {"codec_type": "video", "disposition": {"attached_pic": 1}}]},
            "non-audio stream": {"streams": [{"codec_type": "data"}]},
            "malformed": {"streams": "not-a-list"},
        }
        for name, payload in ffprobe_payloads.items():
            with self.subTest(case=name), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                model = model_directory(root)
                calls = []
                ffprobe_calls = []

                def ffprobe_handler(argv, cwd, env, payload=payload):
                    ffprobe_calls.append(list(argv))
                    return ToolResult(0, stdout=json.dumps(payload) + "\n")

                def child_handler(argv, cwd, env):
                    self.assertEqual(argv[5], "probe")
                    return ToolResult(0, stdout=json.dumps({"ok": True}) + "\n")

                deps = vt.AcquireDeps(
                    caption_fetcher=no_captions_fetcher,
                    which=which_mapping({"yt-dlp": "/opt/bin/yt-dlp", "ffmpeg": "/opt/bin/ffmpeg",
                                         "ffprobe": "/opt/bin/ffprobe"}),
                    runner=structured_tool_runner(
                        calls, child_handler=child_handler, ffprobe_handler=ffprobe_handler),
                    probe_timeout=3)
                result = vt.acquire_transcript(
                    root, VIDEO_ID, languages=("en",), allow_audio_download=True,
                    local_asr_model=model, deps=deps)
                self.assertEqual(result["reason"], "INVALID_INPUT")
                self.assertEqual(result["error"]["stage"], "audio-asr")
                self.assertEqual(result["nextAction"]["kind"], "manual-browser-transcript-fallback")
                self.assertIn("--language-code en", result["nextAction"]["command"])
                self.assertEqual(result["attempts"][-1]["method"], "ffprobe")
                self.assertEqual(result["attempts"][-1]["outcome"], "invalid-input")
                self.assertEqual(len(ffprobe_calls), 1)
                self.assertIsInstance(ffprobe_calls[0], list)
                self.assertIn("-show_entries", ffprobe_calls[0])
                self.assertFalse(any(call["argv"][5] == "transcribe"
                                     for call in calls if len(call["argv"]) > 5 and
                                     call["argv"][0] == sys.executable))
                self.assertFalse(list(root.glob(".acquire-*")))
                self.assertFalse(list(root.glob("*/*/captions.json")))
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            model = model_directory(root)
            calls = []
            deps = vt.AcquireDeps(
                caption_fetcher=no_captions_fetcher,
                which=which_mapping({"yt-dlp": "/opt/bin/yt-dlp", "ffmpeg": "/opt/bin/ffmpeg",
                                     "ffprobe": "/opt/bin/ffprobe"}),
                runner=structured_tool_runner(
                    calls,
                    child_handler=lambda argv, cwd, env: (
                        ToolResult(0, stdout=json.dumps({"ok": True}) + "\n")
                        if argv[5] == "probe" else
                        write_asr_result_file(argv, {
                            "ok": True, "language": "en",
                            "segments": [{"start": 0.0, "end": 1.0, "text": "WebM audio."}]})),
                    audio_handler=lambda argv, cwd, env: (
                        (cwd / "audio.webm").write_bytes(b"synthetic-webm"),
                        ToolResult(0))[1]),
                asr_engine_factory=None)
            result = vt.acquire_transcript(
                root, VIDEO_ID, languages=("en",), allow_audio_download=True,
                local_asr_model=model, deps=deps)
            # No ffprobe_handler means the structured runner's default audio-only JSON is used.
            self.assertEqual(result["status"], "saved")
            self.assertEqual(vt.read_record(root / VIDEO_ID / "en" / "captions.json")
                             ["snippets"][0]["text"], "WebM audio.")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            model = model_directory(root)
            calls = []
            deps = vt.AcquireDeps(
                caption_fetcher=no_captions_fetcher,
                which=which_mapping({"yt-dlp": "/opt/bin/yt-dlp", "ffmpeg": "/opt/bin/ffmpeg",
                                     "ffprobe": "/opt/bin/ffprobe"}),
                runner=structured_tool_runner(
                    calls,
                    child_handler=lambda argv, cwd, env: ToolResult(
                        0, stdout=json.dumps({"ok": True}) + "\n"),
                    audio_handler=lambda argv, cwd, env: (
                        (cwd / "audio.webm").write_bytes(b"synthetic-webm"),
                        ToolResult(0))[1],
                    ffprobe_handler=lambda argv, cwd, env: ToolResult(
                        0, stdout=json.dumps({"streams": [
                            {"codec_type": "audio"}, {"codec_type": "video"}]}) + "\n")))
            result = vt.acquire_transcript(
                root, VIDEO_ID, languages=("en",), allow_audio_download=True,
                local_asr_model=model, deps=deps)
            self.assertEqual(result["reason"], "INVALID_INPUT")
            self.assertEqual(result["attempts"][-1]["method"], "ffprobe")
            self.assertEqual(result["attempts"][-1]["outcome"], "invalid-input")
            self.assertFalse(list(root.glob("*/*/captions.json")))
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            model = model_directory(root)
            calls = []
            engine = FakeAsrEngine(
                lambda audio, kwargs: ([SimpleNamespace(start=0.0, end=1.0, text="Local.")],
                                       SimpleNamespace(language="en")))
            deps = vt.AcquireDeps(
                caption_fetcher=no_captions_fetcher,
                which=which_mapping({"yt-dlp": "/opt/bin/yt-dlp", "ffmpeg": "/opt/bin/ffmpeg"}),
                runner=structured_tool_runner(calls), asr_engine_factory=lambda path: engine)
            result = vt.acquire_transcript(
                root, VIDEO_ID, languages=("en",), allow_audio_download=True,
                local_asr_model=model, deps=deps)
            self.assertEqual(result["status"], "saved")
            skipped = [item for item in result["attempts"] if item["method"] == "ffprobe"]
            self.assertEqual(len(skipped), 1)
            self.assertEqual(skipped[0]["outcome"], "skipped")
            self.assertIn("ffprobe", skipped[0]["detail"])
            self.assertNotIn("ffprobe", [Path(call["argv"][0]).name for call in calls])
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            model = model_directory(root)
            calls = []
            deps = vt.AcquireDeps(
                caption_fetcher=no_captions_fetcher,
                which=which_mapping({"yt-dlp": "/opt/bin/yt-dlp", "ffmpeg": "/opt/bin/ffmpeg"}),
                runner=structured_tool_runner(
                    calls, audio_handler=lambda argv, cwd, env: (
                        (cwd / "audio.mp4").write_bytes(b"video"),
                        ToolResult(0))[1]),
                asr_engine_factory=lambda path: FakeAsrEngine(raising(AssertionError("transcribe forbidden"))))
            result = vt.acquire_transcript(
                root, VIDEO_ID, languages=("en",), allow_audio_download=True,
                local_asr_model=model, deps=deps)
            self.assertEqual(result["reason"], "INVALID_INPUT")
            self.assertEqual(result["error"]["stage"], "audio-asr")
            self.assertEqual(result["attempts"][-1]["method"], "yt-dlp-audio-only")
            self.assertEqual(result["attempts"][-1]["outcome"], "invalid-input")
            self.assertFalse(list(root.glob("*/*/captions.json")))

    def test_acquire_default_asr_subprocess_probe_transcribe_bounds_and_failures(self):
        def valid_transcribe_payload():
            return {"ok": True, "language": "en", "segments": [
                {"start": 0.25, "end": 1.5, "text": "Child transcript."},
                {"start": 2.0, "end": 3.0, "text": "Second child segment."},
            ]}

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            model = model_directory(root)
            calls = []
            child_calls = []
            ffprobe_calls = []

            def child_handler(argv, cwd, env):
                child_calls.append({"argv": list(argv), "env": dict(env)})
                self.assertEqual(argv[7], "en")
                self.assertIn("HF_HUB_OFFLINE", env)
                self.assertEqual(env["HF_HUB_OFFLINE"], "1")
                self.assertEqual(env["TRANSFORMERS_OFFLINE"], "1")
                self.assertNotIn("HTTP_PROXY", env)
                if argv[5] == "probe":
                    self.assertEqual(argv[9], "")
                    return ToolResult(0, stdout=json.dumps({"ok": True}) + "\n")
                self.assertEqual(argv[5], "transcribe")
                self.assertTrue(Path(argv[8]).is_file())
                result_path = Path(argv[9])
                self.assertFalse(result_path.exists())
                return write_asr_result_file(argv, valid_transcribe_payload())

            deps = vt.AcquireDeps(
                caption_fetcher=no_captions_fetcher,
                which=which_mapping({"yt-dlp": "/opt/bin/yt-dlp", "ffmpeg": "/opt/bin/ffmpeg",
                                     "ffprobe": "/opt/bin/ffprobe"}),
                runner=structured_tool_runner(
                    calls, child_handler=child_handler,
                    ffprobe_handler=lambda argv, cwd, env: (
                        ffprobe_calls.append(list(argv)),
                        ToolResult(0, stdout=json.dumps({"streams": [{"codec_type": "audio"}]}) + "\n"))[1]))
            result = vt.acquire_transcript(
                root, VIDEO_ID, languages=("en",), allow_audio_download=True,
                local_asr_model=model, deps=deps)
            self.assertEqual(result["status"], "saved")
            self.assertEqual(len(child_calls), 2)
            self.assertEqual([call["argv"][5] for call in child_calls], ["probe", "transcribe"])
            audio_index = next(index for index, call in enumerate(calls) if "-f" in call["argv"])
            probe_index = next(index for index, call in enumerate(calls)
                               if call["argv"][0] == sys.executable and call["argv"][5] == "probe")
            transcribe_index = next(index for index, call in enumerate(calls)
                                    if call["argv"][0] == sys.executable and call["argv"][5] == "transcribe")
            self.assertLess(probe_index, audio_index)
            self.assertLess(audio_index, transcribe_index)
            self.assertEqual(len(ffprobe_calls), 1)
            record = vt.read_record(root / VIDEO_ID / "en" / "captions.json")
            self.assertEqual(record["snippets"], [
                {"start": 0.25, "duration": 1.25, "text": "Child transcript."},
                {"start": 2.0, "duration": 1.0, "text": "Second child segment."},
            ])
            self.assertEqual(record["provenance"]["kind"], "local-asr-transcription")
            self.assertIn('task="transcribe"', vt.ASR_WORKER_SCRIPT)
            self.assertIn('local_files_only=True', vt.ASR_WORKER_SCRIPT)
            self.assertIn('device="cpu"', vt.ASR_WORKER_SCRIPT)
            self.assertIn('compute_type="int8"', vt.ASR_WORKER_SCRIPT)
            self.assertIn("num_workers=1", vt.ASR_WORKER_SCRIPT)
            self.assertIn("cpu_threads=max(1, min(4", vt.ASR_WORKER_SCRIPT)
            self.assertIn("write_result(result_path", vt.ASR_WORKER_SCRIPT)
            self.assertNotIn("translate", vt.ASR_WORKER_SCRIPT)
            for call in calls:
                self.assertFalse(call["cwd"].exists())
                self.assertFalse(Path(call["env"]["HOME"]).exists())
            transcribe_call = next(call for call in child_calls if call["argv"][5] == "transcribe")
            self.assertFalse(Path(transcribe_call["argv"][9]).exists())
            self.assertFalse(list(root.glob(".acquire-*")))
            self.assertFalse(list(root.rglob(".pending-*")))

        def run_child_case(*, probe_result=None, transcribe_result=None, expected_reason,
                           expected_outcome, expect_audio, forbidden_text=None):
            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                model = model_directory(root)
                calls = []
                probe_payload = probe_result if probe_result is not None else ToolResult(
                    0, stdout=json.dumps({"ok": True}) + "\n")

                def child_handler(argv, cwd, env):
                    if argv[5] == "probe":
                        return probe_payload
                    if transcribe_result is None or isinstance(transcribe_result, dict):
                        payload = valid_transcribe_payload() if transcribe_result is None else transcribe_result
                        return write_asr_result_file(argv, payload)
                    return transcribe_result

                deps = vt.AcquireDeps(
                    caption_fetcher=no_captions_fetcher,
                    which=which_mapping({"yt-dlp": "/opt/bin/yt-dlp", "ffmpeg": "/opt/bin/ffmpeg"}),
                    runner=structured_tool_runner(calls, child_handler=child_handler),
                    asr_timeout=2)
                result = vt.acquire_transcript(
                    root, VIDEO_ID, languages=("en",), allow_audio_download=True,
                    local_asr_model=model, deps=deps)
                self.assertEqual(result["reason"], expected_reason)
                self.assertEqual(result["error"]["stage"], "audio-asr")
                self.assertEqual(result["attempts"][-1]["outcome"], expected_outcome)
                audio_calls = [call for call in calls if "-f" in call["argv"]]
                self.assertEqual(len(audio_calls), 1 if expect_audio else 0)
                self.assertFalse(list(root.glob(".acquire-*")))
                self.assertFalse(list(root.rglob(".pending-*")))
                self.assertFalse(list(root.glob("*/*/captions.json")))
                expected_next = ("stop" if expected_reason == "BLOCKED"
                                 else "manual-browser-transcript-fallback")
                self.assertEqual(result["nextAction"]["kind"], expected_next)
                if expected_next != "stop":
                    self.assertIn("--language-code en", result["nextAction"]["command"])
                if forbidden_text is not None:
                    self.assertNotIn(forbidden_text, json.dumps(result))
                for call in calls:
                    self.assertFalse(call["cwd"].exists())
                    self.assertFalse(Path(call["env"]["HOME"]).exists())

        run_child_case(
            probe_result=ToolResult(0, timedOut=True),
            expected_reason="TRANSIENT_FAILURE", expected_outcome="transient-failure",
            expect_audio=False)
        run_child_case(
            transcribe_result=ToolResult(0, timedOut=True),
            expected_reason="TRANSIENT_FAILURE", expected_outcome="transient-failure",
            expect_audio=True)
        run_child_case(
            transcribe_result=ToolResult(0, outputExceeded=True),
            expected_reason="TRANSIENT_FAILURE", expected_outcome="transient-failure",
            expect_audio=True)
        run_child_case(
            transcribe_result=ToolResult(0, stdout="not json"),
            expected_reason="INVALID_INPUT", expected_outcome="invalid-input",
            expect_audio=True)
        run_child_case(
            probe_result=ToolResult(1, stdout="", stderr=""),
            expected_reason="TRANSIENT_FAILURE", expected_outcome="transient-failure",
            expect_audio=False)
        run_child_case(
            transcribe_result=ToolResult(0, stdout="", stderr=""),
            expected_reason="INVALID_INPUT", expected_outcome="invalid-input",
            expect_audio=True)
        run_child_case(
            probe_result=ToolResult(1, stdout="not json"),
            expected_reason="TRANSIENT_FAILURE", expected_outcome="transient-failure",
            expect_audio=False)
        run_child_case(
            probe_result=ToolResult(2, stdout=json.dumps({"ok": False, "kind": "missing-tool"})),
            expected_reason="MISSING_TOOL", expected_outcome="missing-tool",
            expect_audio=False)
        run_child_case(
            probe_result=ToolResult(3, stdout=json.dumps({"ok": False, "kind": "invalid-input"})),
            expected_reason="INVALID_INPUT", expected_outcome="invalid-input",
            expect_audio=False)
        run_child_case(
            probe_result=ToolResult(4, stdout=json.dumps({"ok": False, "kind": "transient"})),
            expected_reason="TRANSIENT_FAILURE", expected_outcome="transient-failure",
            expect_audio=False)
        run_child_case(
            probe_result=ToolResult(1, stderr="This video is private."),
            expected_reason="BLOCKED", expected_outcome="blocked",
            expect_audio=False)
        run_child_case(
            transcribe_result=ToolResult(1, stderr="members of this channel"),
            expected_reason="BLOCKED", expected_outcome="blocked",
            expect_audio=True)
        run_child_case(
            probe_result=ToolResult(4, stdout=json.dumps({
                "ok": False, "kind": "transient", "errorType": "RuntimeError",
                "errorMessage": "YouTube is blocking requests from your IP."})),
            expected_reason="BLOCKED", expected_outcome="blocked",
            expect_audio=False,
            forbidden_text="YouTube is blocking requests from your IP.")
        run_child_case(
            transcribe_result=ToolResult(7, stdout=json.dumps({
                "ok": False, "kind": "transient", "errorType": "RuntimeError",
                "errorMessage": "This video is blocked in your country"})),
            expected_reason="BLOCKED", expected_outcome="blocked",
            expect_audio=True,
            forbidden_text="This video is blocked in your country")
        run_child_case(
            transcribe_result=ToolResult(3, stdout=json.dumps({
                "ok": False, "kind": "invalid-input", "errorType": "PermissionError",
                "errorMessage": "Permission denied"})),
            expected_reason="INVALID_INPUT", expected_outcome="invalid-input",
            expect_audio=True)
        run_child_case(
            transcribe_result={"ok": True, "language": "en",
                               "segments": [{"start": 2.0, "end": 1.0, "text": "Bad."}]},
            expected_reason="INVALID_INPUT", expected_outcome="invalid-input",
            expect_audio=True)
        run_child_case(
            transcribe_result={"ok": True, "language": "fr", "segments": [
                {"start": 0.0, "end": 1.0, "text": "Bad language."}]},
            expected_reason="INVALID_INPUT", expected_outcome="invalid-input",
            expect_audio=True)

    def test_acquire_model_file_byte_bounds_and_max_tool_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            model = model_directory(root)
            (model / "second.bin").write_bytes(b"second")
            calls = []
            deps = vt.AcquireDeps(
                caption_fetcher=no_captions_fetcher,
                which=which_mapping({"yt-dlp": "/opt/bin/yt-dlp"}),
                runner=structured_tool_runner(calls), asr_engine_factory=forbidden_call)
            with patch.object(vt, "MAX_ASR_MODEL_FILES", 1):
                result = vt.acquire_transcript(
                    root, VIDEO_ID, languages=("en",), allow_audio_download=True,
                    local_asr_model=model, deps=deps)
            self.assertEqual(result["reason"], "INVALID_INPUT")
            self.assertEqual(result["error"]["stage"], "audio-asr")
            self.assertEqual(result["attempts"][-1]["method"], "local-asr")
            self.assertEqual(result["attempts"][-1]["outcome"], "invalid-input")
            self.assertEqual(len([call for call in calls if "-f" in call["argv"]]), 0)
            self.assertFalse(list(root.glob(".acquire-*")))
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            model = model_directory(root, content=b"1234567890")
            calls = []
            deps = vt.AcquireDeps(
                caption_fetcher=no_captions_fetcher,
                which=which_mapping({"yt-dlp": "/opt/bin/yt-dlp"}),
                runner=structured_tool_runner(calls), asr_engine_factory=forbidden_call)
            with patch.object(vt, "MAX_ASR_MODEL_BYTES", 4):
                result = vt.acquire_transcript(
                    root, VIDEO_ID, languages=("en",), allow_audio_download=True,
                    local_asr_model=model, deps=deps)
            self.assertEqual(result["reason"], "INVALID_INPUT")
            self.assertEqual(result["error"]["stage"], "audio-asr")
            self.assertEqual(result["attempts"][-1]["outcome"], "invalid-input")
            self.assertEqual(len([call for call in calls if "-f" in call["argv"]]), 0)
            self.assertFalse(list(root.glob(".acquire-*")))
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            calls = []

            def handler(argv, cwd, env):
                if "--write-subs" in argv:
                    valid = srt_document(("00:00:01,000", "00:00:02,000", "One."))
                    (cwd / "subtitles.en.srt").write_text(valid, encoding="utf-8")
                    (cwd / "subtitles.en-US.srt").write_text(valid, encoding="utf-8")
                return ToolResult(0)

            deps = vt.AcquireDeps(
                caption_fetcher=no_captions_fetcher,
                which=which_mapping({"yt-dlp": "/opt/bin/yt-dlp"}),
                runner=tool_runner(calls, handler), asr_engine_factory=forbidden_call)
            with patch.object(vt, "MAX_TOOL_FILES", 1):
                result = vt.acquire_transcript(root, VIDEO_ID, languages=("en",), deps=deps)
            self.assertEqual(result["reason"], "INVALID_INPUT")
            self.assertEqual(result["error"]["stage"], "native-captions")
            self.assertEqual(result["attempts"][-1]["outcome"], "invalid-input")
            self.assertFalse(list(root.glob(".acquire-*")))
            self.assertFalse(list(root.glob("*/*/captions.json")))

    def test_default_subprocess_runner_tree_kills_and_terminates_early_on_overflow(self):
        with tempfile.TemporaryDirectory() as tmp:
            killpg_calls = []
            created = []

            class FakeProcess:
                def __init__(self):
                    self.pid = 4321
                    self.returncode = None
                    self.killed = False
                    self.kill_calls = 0
                    self.wait_calls = 0
                    self.kwargs = {}
                    created.append(self)

                def wait(self, timeout=None):
                    self.wait_calls += 1
                    if self.wait_calls == 1:
                        raise vt.subprocess.TimeoutExpired(cmd=["fake"], timeout=timeout)
                    return self.returncode

                def kill(self):
                    self.kill_calls += 1
                    self.killed = True
                    self.returncode = -9

            class FakePopen(FakeProcess):
                def __init__(self, args, **kwargs):
                    super().__init__()
                    self.args = list(args)
                    self.kwargs = kwargs
                    self.stdout = io.BytesIO(b"")
                    self.stderr = io.BytesIO(b"")

            def fake_killpg(pid, sig):
                killpg_calls.append((pid, sig))
                created[0].killed = True
                created[0].returncode = -9

            with patch.object(vt.subprocess, "Popen", FakePopen), \
                    patch.object(vt.os, "killpg", fake_killpg):
                result = vt._run_subprocess(
                    ["/fake/tool"], cwd=Path(tmp), env={"PATH": "/bin"}, timeout=1)
            self.assertTrue(result.timedOut)
            self.assertEqual(killpg_calls, [(4321, vt.signal.SIGKILL)])
            self.assertEqual(created[0].kill_calls, 0)
            self.assertTrue(created[0].kwargs["start_new_session"])

        for stream_name in ("stdout", "stderr"):
            with self.subTest(overflow=stream_name), tempfile.TemporaryDirectory() as tmp:
                killpg_calls = []
                created = []

                class CountingStream:
                    def __init__(self, payload):
                        self.payload = payload
                        self.reads = 0
                        self.closed = False

                    def read(self, size=8192):
                        self.reads += 1
                        if self.reads == 1:
                            return self.payload
                        return b""

                    def close(self):
                        self.closed = True

                class FakeProcess:
                    def __init__(self, **kwargs):
                        self.pid = 4321
                        self.returncode = 0
                        self.killed = False
                        self.kwargs = kwargs
                        payload = b"0123456789" if stream_name == "stdout" else b""
                        other = b"0123456789" if stream_name == "stderr" else b""
                        self.stdout = CountingStream(payload)
                        self.stderr = CountingStream(other)
                        created.append(self)

                    def wait(self, timeout=None):
                        return self.returncode

                    def kill(self):
                        self.killed = True
                        self.returncode = -9

                class FakePopen(FakeProcess):
                    def __init__(self, args, **kwargs):
                        super().__init__(**kwargs)
                        self.args = list(args)

                def fake_killpg(pid, sig):
                    killpg_calls.append((pid, sig))
                    created[0].killed = True
                    created[0].returncode = -9

                with patch.object(vt.subprocess, "Popen", FakePopen), \
                        patch.object(vt.os, "killpg", fake_killpg), \
                        patch.object(vt, "MAX_TOOL_OUTPUT_BYTES", 4):
                    result = vt._run_subprocess(
                        ["/fake/tool"], cwd=Path(tmp), env={"PATH": "/bin"}, timeout=1)
                self.assertTrue(result.outputExceeded)
                self.assertFalse(result.timedOut)
                self.assertEqual(killpg_calls, [(4321, vt.signal.SIGKILL)])
                self.assertTrue(created[0].killed)
                self.assertEqual(created[0].stdout.reads, 1)
                self.assertEqual(created[0].stderr.reads, 1)
                self.assertLessEqual(len(result.stdout), 4)
                self.assertLessEqual(len(result.stderr), 4)

        with tempfile.TemporaryDirectory() as tmp, \
                patch.object(vt.os, "name", "nt"), \
                patch.object(vt.subprocess, "CREATE_NEW_PROCESS_GROUP", 0x200, create=True):
            created = []

            class FakeWindowsPopen:
                def __init__(self, args, **kwargs):
                    self.args = list(args)
                    self.kwargs = kwargs
                    self.pid = 777
                    self.returncode = None
                    self.killed = False
                    self.wait_calls = 0
                    self.stdout = io.BytesIO(b"")
                    self.stderr = io.BytesIO(b"")
                    created.append(self)

                def wait(self, timeout=None):
                    self.wait_calls += 1
                    if self.wait_calls == 1:
                        raise vt.subprocess.TimeoutExpired(cmd=self.args, timeout=timeout)
                    return self.returncode

                def kill(self):
                    self.killed = True
                    self.returncode = -9

            with patch.object(vt.subprocess, "Popen", FakeWindowsPopen):
                result = vt._run_subprocess(
                    ["/fake/tool"], cwd=Path(tmp), env={"PATH": "/bin"}, timeout=1)
            self.assertTrue(result.timedOut)
            self.assertNotIn("start_new_session", created[0].kwargs)
            self.assertEqual(created[0].kwargs["creationflags"], 0x200)
            self.assertTrue(created[0].killed)


    def test_fetch_captions_strict_original_language_never_fetches_fallback(self):
        seen = {"fetches": []}

        class FakeSession:
            def __init__(self):
                self.trust_env = True
                self.cookies = SimpleNamespace(clear=lambda: None)

            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

        class FakeTranscript:
            def __init__(self, language_code, language):
                self.video_id = VIDEO_ID
                self.language_code = language_code
                self.language = language
                self.is_generated = False

            def fetch(self):
                seen["fetches"].append(self.language_code)
                return fixture()

        def modules(available):
            requests_module = types.ModuleType("requests")
            requests_module.Session = FakeSession
            youtube_module = types.ModuleType("youtube_transcript_api")

            class FakeYouTubeTranscriptApi:
                def __init__(self, http_client=None):
                    self.http_client = http_client

                def list(self, video_id):
                    return [FakeTranscript(code, language) for code, language in available]

            youtube_module.YouTubeTranscriptApi = FakeYouTubeTranscriptApi
            return {"requests": requests_module, "youtube_transcript_api": youtube_module}

        with patch.dict(sys.modules, modules([("fr", "French")])):
            legacy = vt.fetch_captions(VIDEO_ID, ("en",))
            self.assertEqual([item.text for item in legacy], [item.text for item in fixture()])
            self.assertEqual(seen["fetches"], ["fr"])
            with self.assertRaises(ValueError) as raised:
                vt.fetch_captions(VIDEO_ID, ("en",), strict=True)
            self.assertIn("original language", str(raised.exception))
            self.assertEqual(seen["fetches"], ["fr"])
        with patch.dict(sys.modules, modules([("fr", "French"), ("en", "English")])):
            seen["fetches"].clear()
            selected = vt.fetch_captions(VIDEO_ID, ("en",), strict=True)
            self.assertEqual([item.text for item in selected], [item.text for item in fixture()])
            self.assertEqual(seen["fetches"], ["en"])
        with tempfile.TemporaryDirectory() as tmp, \
                patch.dict(sys.modules, modules([("fr", "French")])):
            seen["fetches"].clear()
            deps = vt.AcquireDeps(
                which=which_mapping({}), runner=forbidden_call,
                asr_engine_factory=forbidden_call)
            result = vt.acquire_transcript(Path(tmp), VIDEO_ID, languages=("en",), deps=deps)
            self.assertEqual(result["reason"], "MISSING_TOOL")
            self.assertEqual(seen["fetches"], [])
            self.assertEqual(result["attempts"][1]["method"], "caption-api")
            self.assertEqual(result["attempts"][1]["outcome"], "no-captions")
            self.assertFalse(list(Path(tmp).glob("*/*/captions.json")))

    def test_acquire_default_asr_result_file_decoupled_from_stdout_and_bounded(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            model = model_directory(root)
            calls = []
            result_paths = []
            segments = [
                {"start": round(index * 0.1, 3), "end": round(index * 0.1 + 0.05, 3),
                 "text": f"Segment {index} " + ("x" * 80)}
                for index in range(4000)
            ]
            payload = {"ok": True, "language": "en", "segments": segments}

            def child_handler(argv, cwd, env):
                if argv[5] == "probe":
                    return ToolResult(0, stdout=json.dumps({"ok": True}) + "\n")
                result_paths.append(Path(argv[9]))
                response = write_asr_result_file(argv, payload)
                self.assertGreater(Path(argv[9]).stat().st_size, vt.MAX_TOOL_OUTPUT_BYTES)
                self.assertLessEqual(len(response.stdout), vt.MAX_TOOL_OUTPUT_BYTES)
                return response

            deps = vt.AcquireDeps(
                caption_fetcher=no_captions_fetcher,
                which=which_mapping({"yt-dlp": "/opt/bin/yt-dlp"}),
                runner=structured_tool_runner(calls, child_handler=child_handler))
            result = vt.acquire_transcript(
                root, VIDEO_ID, languages=("en",), allow_audio_download=True,
                local_asr_model=model, deps=deps)
            self.assertEqual(result["status"], "saved")
            record = vt.read_record(root / VIDEO_ID / "en" / "captions.json")
            self.assertEqual(len(record["snippets"]), 4000)
            self.assertEqual(record["snippets"][0]["text"], segments[0]["text"])
            self.assertEqual(record["snippets"][-1]["text"], segments[-1]["text"])
            self.assertEqual(record["provenance"]["kind"], "local-asr-transcription")
            self.assertEqual(len(result_paths), 1)
            self.assertFalse(result_paths[0].exists())
            self.assertFalse(list(root.glob(".acquire-*")))
            self.assertFalse(list(root.rglob(".pending-*")))
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            model = model_directory(root)
            calls = []
            result_paths = []
            payload = {"ok": True, "language": "en", "segments": [
                {"start": index * 0.1, "end": index * 0.1 + 0.05, "text": "x" * 40}
                for index in range(50)
            ]}

            def child_handler(argv, cwd, env):
                if argv[5] == "probe":
                    return ToolResult(0, stdout=json.dumps({"ok": True}) + "\n")
                result_paths.append(Path(argv[9]))
                return write_asr_result_file(argv, payload)

            deps = vt.AcquireDeps(
                caption_fetcher=no_captions_fetcher,
                which=which_mapping({"yt-dlp": "/opt/bin/yt-dlp"}),
                runner=structured_tool_runner(calls, child_handler=child_handler))
            with patch.object(vt, "MAX_ASR_RESULT_BYTES", 200):
                result = vt.acquire_transcript(
                    root, VIDEO_ID, languages=("en",), allow_audio_download=True,
                    local_asr_model=model, deps=deps)
            self.assertEqual(result["reason"], "INVALID_INPUT")
            self.assertEqual(result["error"]["stage"], "audio-asr")
            self.assertEqual(result["attempts"][-1]["method"], "local-asr")
            self.assertEqual(result["attempts"][-1]["outcome"], "invalid-input")
            self.assertEqual(len(result_paths), 1)
            self.assertFalse(result_paths[0].exists())
            self.assertFalse(list(root.glob(".acquire-*")))
            self.assertFalse(list(root.glob("*/*/captions.json")))
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            model = model_directory(root)
            calls = []
            result_paths = []

            def child_handler(argv, cwd, env):
                if argv[5] == "probe":
                    return ToolResult(0, stdout=json.dumps({"ok": True}) + "\n")
                result_paths.append(Path(argv[9]))
                Path(argv[9]).write_text("{bad json", encoding="utf-8")
                return ToolResult(0, stdout=json.dumps({"ok": True}) + "\n")

            deps = vt.AcquireDeps(
                caption_fetcher=no_captions_fetcher,
                which=which_mapping({"yt-dlp": "/opt/bin/yt-dlp"}),
                runner=structured_tool_runner(calls, child_handler=child_handler))
            result = vt.acquire_transcript(
                root, VIDEO_ID, languages=("en",), allow_audio_download=True,
                local_asr_model=model, deps=deps)
            self.assertEqual(result["reason"], "INVALID_INPUT")
            self.assertEqual(result["error"]["stage"], "audio-asr")
            self.assertEqual(result["attempts"][-1]["outcome"], "invalid-input")
            self.assertTrue(result_paths)
            self.assertFalse(result_paths[0].exists())
            self.assertFalse(list(root.glob(".acquire-*")))
            self.assertFalse(list(root.glob("*/*/captions.json")))

    def test_cached_provenance_validation_accepts_coherent_and_rejects_invalid(self):
        digests = {"modelDigest": "a" * 64, "audioSha256": "b" * 64}
        base_native = {
            "kind": "native-manual-captions", "origin": "native-captions",
            "method": "caption-api", "isGenerated": False, "languageCode": "en",
            "importedAt": "2026-01-01T00:00:00+00:00",
        }
        base_native_auto = {**base_native, "kind": "native-automatic-captions",
                            "isGenerated": True}
        base_asr = {
            "kind": "local-asr-transcription", "origin": "local-asr",
            "method": "local-asr", "engine": "faster-whisper", "task": "transcribe",
            "languageCode": "en", "modelName": "model-dir", **digests,
            "audioBytes": 123, "importedAt": "2026-01-01T00:00:00+00:00",
        }
        base_panel = {
            "kind": "official-transcript-panel-html",
            "source": f"https://www.youtube.com/watch?v={VIDEO_ID}",
            "sha256": "c" * 64, "bytes": 123,
            "importedAt": "2026-01-01T00:00:00+00:00",
        }
        valid_cases = (
            ("native manual", base_native, False),
            ("native automatic", base_native_auto, True),
            ("local asr", base_asr, False),
            ("panel", base_panel, False),
            ("seeded archive", {"kind": "seeded-public-archive", "reference": "public-example"}, False),
        )
        for name, provenance, generated in valid_cases:
            with self.subTest(valid=name):
                vt._validate_cached_record(archive_record(
                    isGenerated=generated, provenance=provenance))
        invalid_cases = (
            ("not dict", "bad", False, True),
            ("non-string key", {**base_native, 123: "x"}, False, False),
            ("non-json object", {**base_native, "extra": object()}, False, False),
            ("nan", {**base_native, "ratio": float("nan")}, False, False),
            ("long string", {**base_native, "note": "x" * 5000}, False, True),
            ("language mismatch", {**base_native, "languageCode": "fr"}, False, True),
            ("native missing languageCode", {key: value for key, value in base_native.items()
                                             if key != "languageCode"}, False, True),
            ("native missing importedAt", {key: value for key, value in base_native.items()
                                           if key != "importedAt"}, False, True),
            ("local asr missing languageCode", {key: value for key, value in base_asr.items()
                                                if key != "languageCode"}, False, True),
            ("local asr language mismatch", {**base_asr, "languageCode": "fr"}, False, True),
            ("local asr missing importedAt", {key: value for key, value in base_asr.items()
                                              if key != "importedAt"}, False, True),
            ("invalid importedAt", {**base_native, "importedAt": "not-a-time"}, False, True),
            ("native manual generated record", base_native, True, True),
            ("native manual generated provenance", {**base_native, "isGenerated": True}, False, True),
            ("native automatic manual record", base_native_auto, False, True),
            ("native origin wrong", {**base_native, "origin": "other"}, False, True),
            ("native method type", {**base_native, "method": 5}, False, True),
            ("local asr translate", {**base_asr, "task": "translate"}, False, True),
            ("local asr missing task", {key: value for key, value in base_asr.items()
                                        if key != "task"}, False, True),
            ("local asr origin wrong", {**base_asr, "origin": "native-captions"}, False, True),
            ("local asr method wrong", {**base_asr, "method": "caption-api"}, False, True),
            ("local asr generated record", base_asr, True, True),
            ("local asr engine type", {**base_asr, "engine": 5}, False, True),
            ("local asr model path", {**base_asr, "modelName": "dir/model.bin"}, False, True),
            ("local asr absolute model path", {**base_asr, "modelName": "/abs/model"}, False, True),
            ("local asr model digest", {**base_asr, "modelDigest": "short"}, False, True),
            ("local asr audio hash", {**base_asr, "audioSha256": "z" * 64}, False, True),
            ("local asr audio bytes bool", {**base_asr, "audioBytes": True}, False, True),
            ("local asr audio bytes negative", {**base_asr, "audioBytes": -1}, False, True),
            ("local asr audio bytes string", {**base_asr, "audioBytes": "10"}, False, True),
            ("local asr audio bytes too big",
             {**base_asr, "audioBytes": vt.MAX_AUDIO_BYTES + 1}, False, True),
            ("panel sha bad", {**base_panel, "sha256": "zz"}, False, True),
            ("panel bytes negative", {**base_panel, "bytes": -1}, False, True),
            ("panel bytes bool", {**base_panel, "bytes": True}, False, True),
            ("panel bytes string", {**base_panel, "bytes": "10"}, False, True),
            ("panel bytes too big", {**base_panel, "bytes": vt.MAX_BYTES * 2 + 1}, False, True),
            ("oversized provenance",
             {"kind": "unknown", **{f"key{index}": "v" * 100 for index in range(700)}}, False, True),
        )
        for name, provenance, generated, serializable in invalid_cases:
            with self.subTest(invalid=name):
                with self.assertRaises(ValueError):
                    vt._validate_cached_record(archive_record(
                        isGenerated=generated, provenance=provenance))
            if not serializable:
                continue
            with self.subTest(no_overwrite=name), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                target = root / VIDEO_ID / "en"
                target.mkdir(parents=True)
                record = archive_record(isGenerated=generated, provenance=provenance)
                path = target / "captions.json"
                original = json.dumps(record, ensure_ascii=False, indent=2) + "\n"
                path.write_text(original, encoding="utf-8")
                deps = vt.AcquireDeps(
                    caption_fetcher=forbidden_call, which=forbidden_call,
                    runner=forbidden_call, asr_engine_factory=forbidden_call)
                result = vt.acquire_transcript(root, VIDEO_ID, languages=("en",), deps=deps)
                self.assertEqual(result["reason"], "INVALID_INPUT")
                self.assertEqual(result["error"]["stage"], "cache")
                self.assertEqual(result["attempts"][0]["outcome"], "invalid-input")
                self.assertEqual(path.read_text(encoding="utf-8"), original)
                self.assertFalse((root / ".locks").exists())
                self.assertFalse(list(root.glob(".acquire-*")))


if __name__ == "__main__":
    unittest.main()
