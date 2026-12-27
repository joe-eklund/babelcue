import pytest

from app.classify.languages import from_filename_token, named_in, normalize, of_audio
from app.classify.rules import Audio, Subtitle, Thresholds, classify

EN = [Audio(1, "en", True)]


def sub(n=2, language="en", kind="text", **kw):
    kw.setdefault("codec", "subrip" if kind == "text" else "hdmv_pgs_subtitle")
    return Subtitle(f"Track #{n}", language, kind, **kw)


@pytest.mark.parametrize(("subs", "status", "matched"), [
    ([], "MISSING", None),
    ([sub(language="fr")], "MISSING", None),
    ([sub(language=None)], "MISSING", None),
    ([sub()], "DERIVABLE", 0),
    ([sub(kind="bitmap")], "BITMAP_ONLY", None),
    ([sub(kind="bitmap"), sub(3)], "DERIVABLE", 1),
    ([sub(), sub(3, is_forced=True)], "OK_TAGGED", 1),
    ([sub(kind="bitmap", is_forced=True)], "OK_TAGGED", 0),
    ([sub(), sub(3, language="fr", is_forced=True)], "DERIVABLE", 0),
    ([sub(), sub(3, title="English (FORCED)")], "FIXABLE_UNTAGGED", 1),
    ([sub(), sub(3, title="Foreign parts")], "FIXABLE_UNTAGGED", 1),
    ([sub(), sub(3, title="Signs & Songs")], "FIXABLE_UNTAGGED", 1),
    # Only text tracks can be fixed; a forced-looking image track is still an image.
    ([sub(kind="bitmap", title="Forced")], "BITMAP_ONLY", None),
])
def test_statuses(subs, status, matched):
    result = classify(EN, subs)
    assert (result.status, result.matched) == (status, matched)
    assert len(result.reasons) >= 2


@pytest.mark.parametrize(("small", "status"), [
    (2, "DERIVABLE"), (3, "FIXABLE_UNTAGGED"), (149, "FIXABLE_UNTAGGED"), (150, "DERIVABLE"),
])
def test_frame_ratio_boundaries(small, status):
    subs = [sub(frame_count=1000), sub(3, frame_count=small)]
    assert classify(EN, subs).status == status


def test_thresholds_are_configurable():
    subs = [sub(frame_count=1000), sub(3, frame_count=200)]
    assert classify(EN, subs, Thresholds(max_ratio=0.25)).status == "FIXABLE_UNTAGGED"


def test_bytes_compare_only_within_one_format():
    big_ass = sub(codec="ass", byte_count=900_000)
    assert classify(EN, [big_ass, sub(3, byte_count=40_000)]).status == "DERIVABLE"
    assert classify(EN, [sub(byte_count=400_000), sub(3, byte_count=4_000)]).status == (
        "FIXABLE_UNTAGGED"
    )


def test_frame_counts_win_over_bytes():
    subs = [sub(frame_count=1000, byte_count=90_000), sub(3, frame_count=900, byte_count=900)]
    assert classify(EN, subs).status == "DERIVABLE"


def test_pgs_counts_two_packets_per_event():
    subs = [sub(kind="bitmap", frame_count=2000), sub(3, frame_count=200)]
    assert classify(EN, subs).status == "DERIVABLE"  # 200 of 1000 events, not of 2000
    subs = [sub(kind="bitmap", frame_count=2000), sub(3, frame_count=100)]
    assert classify(EN, subs).status == "FIXABLE_UNTAGGED"


@pytest.mark.parametrize(("subs", "needed"), [
    ([sub()], False),
    ([sub(), sub(3)], True),
    ([sub(frame_count=10), sub(3, frame_count=11)], False),
    ([sub(frame_count=10), sub(3)], True),
    ([sub(), sub(3, language="fr")], False),
])
def test_packet_count_only_for_ambiguous_files(subs, needed):
    assert classify(EN, subs).needs_packet_count is needed


@pytest.mark.parametrize(("audio", "language", "source"), [
    ([Audio(1, "fr"), Audio(2, "en", True)], "en", "default_flag"),
    ([Audio(1, "fr"), Audio(2, "en")], "fr", "heuristic"),
    ([Audio(1, None, True), Audio(2, "ja")], "ja", "heuristic"),
    ([Audio(1, None, True)], None, None),
    ([], None, None),
])
def test_main_language(audio, language, source):
    result = classify(audio, [sub()], languages=["de"])
    assert (result.main_language, result.language_source) == (language, source)
    assert (result.status == "UNKNOWN") is (language is None)


def test_language_override():
    result = classify([Audio(1, None)], [sub()], language_override="en")
    assert (result.status, result.language_source) == ("DERIVABLE", "override")
    assert classify(EN, [sub()], language_override="ja").status == "OK_TAGGED"


ZH, ZH_EN = [Audio(1, "zh", True)], [Audio(1, "zh", True), Audio(2, "en")]


@pytest.mark.parametrize(("audio", "subs", "language", "status", "matched"), [
    # No audio in the viewer's language: any full subtitle in it will do.
    (ZH, [sub(language="zh"), sub(3, is_forced=True)], "zh", "OK_TAGGED", 1),
    (ZH, [sub()], "zh", "OK_TAGGED", 0),
    (ZH, [sub(kind="bitmap")], "zh", "OK_TAGGED", 0),
    (ZH, [sub(language="zh")], "zh", "MISSING", None),
    (ZH, [sub(language="zh", frame_count=1000), sub(3, frame_count=20)], "zh", "MISSING", None),
    (ZH, [sub(frame_count=20), sub(3, frame_count=1000)], "zh", "OK_TAGGED", 1),
    # Audio in the viewer's language, though not the default: forced subtitles matter.
    (ZH_EN, [sub()], "en", "DERIVABLE", 0),
    (ZH_EN, [sub(), sub(3, is_forced=True)], "en", "OK_TAGGED", 1),
    (ZH_EN, [sub(language="zh")], "en", "MISSING", None),
    ([Audio(1, "zh", True), Audio(2, "en", title="Director's Commentary")], [sub()], "zh",
     "OK_TAGGED", 0),
])
def test_viewer_language(audio, subs, language, status, matched):
    result = classify(audio, subs)
    assert (result.main_language, result.status, result.matched) == (language, status, matched)
    assert not result.needs_packet_count


@pytest.mark.parametrize(("audio", "subs", "status", "matched"), [
    (ZH_EN, [], "MISSING", None),
    (ZH_EN, [sub()], "OK_TAGGED", 0),
    (ZH_EN, [sub(kind="bitmap")], "OK_TAGGED", 0),
    # A forced subtitle is for the dub, unless its size says otherwise.
    (ZH_EN, [sub(is_forced=True)], "MISSING", None),
    (ZH_EN, [sub(title="Signs & Songs")], "MISSING", None),
    (ZH_EN, [sub(is_forced=True), sub(3)], "OK_TAGGED", 1),
    (ZH_EN, [sub(is_forced=True, frame_count=900), sub(3, "zh", frame_count=1000)],
     "OK_TAGGED", 0),
    (ZH_EN, [sub(is_forced=True, frame_count=20), sub(3, "zh", frame_count=1000)],
     "MISSING", None),
    (ZH_EN, [sub(is_forced=True, frame_count=20),
             sub(3, "fr", is_forced=True, frame_count=20)], "MISSING", None),
    # Without a dub, nothing changes, nor if the default audio is in the viewer's language.
    (ZH, [sub(is_forced=True)], "OK_TAGGED", 0),
    ([Audio(1, "zh", True), Audio(2, "en", title="Commentary")], [sub(is_forced=True)],
     "OK_TAGGED", 0),
    ([Audio(1, "en", True), Audio(2, "zh")], [sub()], "DERIVABLE", 0),
])
def test_prefer_original_audio(audio, subs, status, matched):
    result = classify(audio, subs, prefer_original=True)
    assert (result.status, result.matched) == (status, matched)


def test_prefer_original_audio_says_why():
    result = classify(ZH_EN, [sub(is_forced=True)], prefer_original=True)
    assert result.reasons[1:] == [
        "You need a full subtitle to watch it in 'zh' (PREFER_ORIGINAL_AUDIO). "
        "Audio track #2 is a 'en' dub.",
        "Track #2 is a forced subtitle, probably for the dub.",
    ]


SILENT = Audio(1, "zxx", True)
COMMENTARY = Audio(2, "en", title="Commentary by a historian")


@pytest.mark.parametrize(("audio", "subs", "status", "matched"), [
    ([SILENT], [], "NOT_APPLICABLE", None),
    ([SILENT], [sub(language="fr")], "NOT_APPLICABLE", None),
    ([SILENT], [sub(language="fr"), sub(3)], "OK_TAGGED", 1),
    ([SILENT, COMMENTARY], [], "NOT_APPLICABLE", None),
    ([Audio(1, "zxx"), COMMENTARY], [], "NOT_APPLICABLE", None),
    # Real speech in another track, such as a music-only track that is the default.
    ([SILENT, Audio(2, "en")], [sub()], "DERIVABLE", 0),
    ([Audio(1, "en", True), Audio(2, "zxx")], [sub()], "DERIVABLE", 0),
])
@pytest.mark.parametrize("prefer_original", [False, True])
def test_no_speech(audio, subs, status, matched, prefer_original):
    result = classify(audio, subs, prefer_original=prefer_original)
    assert (result.status, result.matched) == (status, matched)
    assert not result.needs_packet_count


def test_no_speech_can_be_corrected():
    assert classify([SILENT], [sub()], language_override="en").status == "DERIVABLE"


@pytest.mark.parametrize(("title", "subs", "language", "status"), [
    ("Japanese and English", [], "en", "MISSING"),
    ("Japanese and English", [sub()], "en", "DERIVABLE"),
    ("English/Japanese 5.1", [sub(is_forced=True)], "en", "OK_TAGGED"),
    ("Japanese, Korean", [], "ja", "MISSING"),
    ("Japanese, Korean", [sub()], "ja", "OK_TAGGED"),
    ("Surround 5.1", [sub()], None, "UNKNOWN"),
    (None, [sub()], None, "UNKNOWN"),
])
def test_multiple_languages(title, subs, language, status):
    result = classify([Audio(1, "mul", True, title)], subs)
    assert (result.main_language, result.status) == (language, status)
    assert "multiple languages" in result.reasons[0]


def test_several_viewer_languages():
    audio = [Audio(1, "zh", True), Audio(2, "fr"), Audio(3, "en")]
    assert classify(audio, [], languages=["en", "fr"]).main_language == "en"
    assert classify(audio, [], languages=["fr", "en"]).main_language == "fr"
    # The default audio track wins when the viewer understands it.
    assert classify([Audio(1, "fr", True), Audio(2, "en")], [],
                    languages=["en", "fr"]).main_language == "fr"
    assert classify(ZH, [sub(language="fr")], languages=["en", "fr"]).status == "OK_TAGGED"


@pytest.mark.parametrize(("tag", "code"), [
    ("eng", "en"), ("en-US", "en"), ("EN", "en"), ("English", "en"), ("fre", "fr"),
    ("fra", "fr"), ("ger", "de"), ("chi", "zh"), ("zh-Hans", "zh"), ("nob", "no"),
    ("tlh", "tlh"), ("und", None), ("zxx", None), ("", None), (None, None), ("x1", None),
])
def test_normalize(tag, code):
    assert normalize(tag) == code


@pytest.mark.parametrize(("tag", "code"), [
    ("zxx", "zxx"), ("MUL", "mul"), ("zxx-x", "zxx"), ("und", None), (None, None), ("eng", "en"),
])
def test_audio_labels_are_kept(tag, code):
    assert of_audio(tag) == code


def test_languages_named_in_a_title():
    assert named_in("Japanese & English (Japanese dub)") == ["ja", "en"]
    assert named_in("Stereo") == named_in(None) == []


def test_filename_tokens_must_be_known():
    assert from_filename_token("eng") == "en"
    assert from_filename_token("cut") is None
