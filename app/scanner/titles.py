"""Guess movie or series from a path. Deliberately small: guessit is Phase 2."""

import os
import re
from dataclasses import dataclass

_EPISODE = re.compile(r"(?<![A-Za-z0-9])S(\d{1,4})[ ._-]*E(\d{1,4})", re.IGNORECASE)
_EPISODE_X = re.compile(r"(?<![A-Za-z0-9])(\d{1,2})x(\d{2,3})(?![0-9])", re.IGNORECASE)
_SEASON_TAG = re.compile(r"(?<![A-Za-z0-9])S\d{1,4}(?![A-Za-z0-9])", re.IGNORECASE)
_SEASON_DIR = re.compile(r"^(?:season|series|staffel|saison)[ ._-]*(\d{1,4})\b", re.IGNORECASE)
_SEASON_DIR_SHORT = re.compile(r"^S(\d{1,4})$", re.IGNORECASE)
_SPECIALS_DIR = re.compile(r"^specials?$", re.IGNORECASE)
_YEAR_PAREN = re.compile(r"[(\[]((?:19|20)\d\d)[)\]]")
_YEAR = re.compile(r"(?<![A-Za-z0-9])((?:19|20)\d\d)(?![A-Za-z0-9])")
_ID_TAG = re.compile(r"[\[{](?:tmdb|tvdb|imdb)(?:id)?[-=][^\]}]*[\]}]", re.IGNORECASE)
_ARTICLE = re.compile(r"^(?:the|a|an)\s+", re.IGNORECASE)


@dataclass(frozen=True)
class Guess:
    key: str  # files with the same key belong to one title
    title_kind: str  # movie, series, unknown
    file_kind: str  # movie, episode, unknown
    name: str
    year: int | None = None
    season: int | None = None
    episode: int | None = None

    @property
    def sort_name(self) -> str:
        return _ARTICLE.sub("", self.name).casefold()


def _tidy(text: str) -> str:
    text = _ID_TAG.sub(" ", text)
    if " " not in text.strip():
        text = text.replace(".", " ")
    text = re.sub(r"[_\s]+", " ", text)
    return text.strip(" -.([{")


def _norm(name: str) -> str:
    name = name.casefold().replace("&", "and").replace("'", "").replace("’", "")
    return re.sub(r"[\W_]+", " ", name).strip()


def _split_year(text: str) -> tuple[str, int | None]:
    """Split 'Name (2010) junk'. The last year wins: 'Blade Runner 2049 2017'."""
    text = _ID_TAG.sub(" ", text)
    for pattern in (_YEAR_PAREN, _YEAR):
        for found in reversed(list(pattern.finditer(text))):
            if name := _tidy(text[: found.start()]):
                return name, int(found[1])
    return _tidy(text), None


def _season_dir(name: str) -> int | None:
    if _SPECIALS_DIR.match(name):
        return 0
    found = _SEASON_DIR.match(name) or _SEASON_DIR_SHORT.match(name)
    return int(found[1]) if found else None


def _series(name: str, year: int | None, season: int | None, episode: int | None) -> Guess:
    return Guess(f"series:{_norm(name)}:{year or ''}", "series", "episode",
                 name, year, season, episode)


def guess(path: str, root: str) -> Guess:
    parts = os.path.relpath(path, root).split(os.sep)
    folders, stem = parts[:-1], os.path.splitext(parts[-1])[0]

    tag = _EPISODE.search(stem) or _EPISODE_X.search(stem)
    season = int(tag[1]) if tag else None
    episode = int(tag[2]) if tag else None

    # Show/Season 01/file: the folder structure is the best evidence there is.
    if len(folders) >= 2 and (from_dir := _season_dir(folders[-1])) is not None:
        name, year = _split_year(folders[-2])
        if name:
            return _series(name, year, from_dir if season is None else season, episode)

    if tag:
        name, year = _split_year(stem[: tag.start()])
        if folders:
            cut = _EPISODE.search(folders[-1]) or _SEASON_TAG.search(folders[-1])
            folder = folders[-1][: cut.start()] if cut else folders[-1]
            folder_name, folder_year = _split_year(folder)
            # Use the folder when the file has no name, or to learn the show's year.
            if folder_name and (not name or _norm(name) == _norm(folder_name)):
                name, year = folder_name, year or folder_year
        if name:
            return _series(name, year, season, episode)

    for candidate in [stem, *folders[-1:]]:
        name, year = _split_year(candidate)
        if name and year:
            return Guess(f"movie:{_norm(name)}:{year}", "movie", "movie", name, year)

    # Unknown: group by folder. The key has the full path, so that every
    # 'Featurettes' folder does not end up as one title.
    if folders:
        name = _tidy(folders[-1]) or folders[-1]
        return Guess(f"unknown:{os.path.dirname(path)}", "unknown", "unknown", name)
    return Guess(f"unknown:{path}", "unknown", "unknown", _tidy(stem) or stem)
