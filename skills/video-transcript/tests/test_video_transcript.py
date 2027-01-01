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


if __name__ == "__main__":
    unittest.main()
