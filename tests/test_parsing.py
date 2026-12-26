import json
from pathlib import Path

import pytest

from app.config import Settings
from app.probe.parser import parse
from app.scanner.sidecars import Sidecar, describe, match, signature
from app.scanner.titles import guess

RECORDED = Path(__file__).parent / "fixtures" / "bluray_pgs.json"


def test_recorded_mkvmerge_file_with_pgs():
    result = parse(json.loads(RECORDED.read_text()), "/m/a.mkv")
    assert (result.container, result.duration) == ("mkv", 7265.1)
    assert [(a.language, a.channels, a.is_default) for a in result.audio] == [
        ("en", 8, True), ("fr", 6, False)]
    full, forced, broken = result.subtitles
    assert (full.codec, full.format_kind, full.frame_count) == (
        "hdmv_pgs_subtitle", "bitmap", 2914)
    assert full.duration == pytest.approx(7100.5)
    assert forced.is_forced and forced.frame_count == 24  # tag with -eng suffix
    assert (broken.frame_count, broken.stats_source, broken.language) == (None, "none", None)
    assert broken.title == "NUL here"


def test_empty_probe():
    result = parse({}, "/m/a.mkv")
    assert (result.container, result.audio, result.subtitles) == (None, [], [])


def test_mp4_default_handler_names_are_not_titles():
    stream = {"index": 2, "codec_type": "subtitle", "codec_name": "mov_text", "nb_frames": "9",
              "tags": {"handler_name": "SubtitleHandler", "language": "eng"}}
    track = parse({"streams": [stream]}, "/m/a.mp4").subtitles[0]
    assert (track.title, track.frame_count, track.stats_source) == (None, 9, "tag")


@pytest.mark.parametrize(("name", "language", "forced", "title"), [
    ("Movie (2010).en.srt", "en", False, None),
    ("Movie (2010).eng.forced.srt", "en", True, None),
    ("Movie (2010).forced.en-US.ass", "en", True, None),
    ("Movie (2010).en.hi.srt", "en", False, "hi"),
    ("Movie (2010).hi.srt", "hi", False, None),
    ("Movie (2010).srt", None, False, None),
    ("Movie (2010).Signs.English.srt", "en", False, "Signs"),
])
def test_sidecar_names(name, language, forced, title):
    info = describe("/m/Movie (2010).mkv", f"/m/{name}")
    assert (info.language, info.is_forced, info.title) == (language, forced, title)


def test_sidecar_matching_prefers_the_longest_stem():
    videos = ["Film.mkv", "Film.Extended.mkv", "Film 2.mkv"]
    subs = ["Film.en.srt", "Film.Extended.en.srt", "Film 2.srt", "Other.srt"]
    assert match(videos, subs) == {
        "Film.mkv": ["Film.en.srt"], "Film.Extended.mkv": ["Film.Extended.en.srt"],
        "Film 2.mkv": ["Film 2.srt"],
    }


def test_sidecar_signature():
    a, b = Sidecar("/m/a.srt", 1, 1), Sidecar("/m/b.srt", 1, 1)
    assert signature([]) == ""
    assert signature([a, b]) == signature([b, a])
    assert len({signature(x) for x in ([a], [a, b], [Sidecar("/m/a.srt", 2, 1)])}) == 3


@pytest.mark.parametrize(("path", "kind", "name", "year", "season", "episode"), [
    ("Show/Season 01/Show S01E02.mkv", "series", "Show", None, 1, 2),
    ("Show (2005) {tvdb-1}/Season 2/Show - s02e03 - X.mkv", "series", "Show", 2005, 2, 3),
    ("Show/Specials/Making of.mkv", "series", "Show", None, 0, None),
    ("Show/S01/e1.mkv", "series", "Show", None, 1, None),
    ("Show (2005)/Show.S01E02.1080p.mkv", "series", "Show", 2005, 1, 2),
    ("Show.S01.1080p-GRP/s01e04.mkv", "series", "Show", None, 1, 4),
    ("Downloads/Show.Name.S01E02.mkv", "series", "Show Name", None, 1, 2),
    ("Show 3x07.mkv", "series", "Show", None, 3, 7),
    ("Movie (2010)/Movie (2010).mkv", "movie", "Movie", 2010, None, None),
    ("Movie.Name.2010.1080p.BluRay.x264.mkv", "movie", "Movie Name", 2010, None, None),
    ("Movie (2010)/movie-1080p.mkv", "movie", "Movie", 2010, None, None),
    ("Blade.Runner.2049.2017.mkv", "movie", "Blade Runner 2049", 2017, None, None),
    ("2001 A Space Odyssey (1968).mkv", "movie", "2001 A Space Odyssey", 1968, None, None),
    ("1917 (2019).mkv", "movie", "1917", 2019, None, None),
    ("Clip 1920x1080.mkv", "unknown", "Clip 1920x1080", None, None, None),
    ("Home videos/beach.mkv", "unknown", "Home videos", None, None, None),
])
def test_titles(path, kind, name, year, season, episode):
    g = guess(f"/media/x/{path}", "/media/x")
    assert (g.title_kind, g.name, g.year, g.season, g.episode) == (
        kind, name, year, season, episode)


def test_title_grouping_keys():
    def key(path):
        return guess(f"/m/{path}", "/m").key

    assert key("The Show/Season 1/a S01E01.mkv") == key("the.show.S02E01.mkv")
    assert key("Dune (1984).mkv") != key("Dune (2021).mkv")
    assert key("A (2001)/Featurettes/x.mkv") != key("B (2002)/Featurettes/x.mkv")


def test_settings():
    s = Settings(storage_profile="network", probe_concurrency="", media_paths="/a/, /b,/a")
    assert (s.effective_probe_concurrency, s.effective_probe_timeout) == (2, 180)
    assert s.roots == ["/a", "/b"]
    assert (Settings().languages, Settings(my_languages=" ").languages) == (["en"], ["en"])
    assert Settings(my_languages="eng, French,en").languages == ["en", "fr"]
    with pytest.raises(ValueError, match="'x1' is not a language code"):
        Settings(my_languages="en,x1")
    assert (Settings(tz="").tz, Settings(tz=" Asia/Tokyo ").tz) == ("", "Asia/Tokyo")
    with pytest.raises(ValueError, match="'Los Angeles' is not a time zone"):
        Settings(tz="Los Angeles")
    s = Settings(database_url="postgresql://u:sec%40ret@db/x")
    assert s.sqlalchemy_url == "postgresql+psycopg://u:sec%40ret@db/x"
    assert "ret" not in s.public_view()["DATABASE_URL"]
