"""Filters shared by the title list, facets, episode list and CSV export.

Lists read title_rollup. A rollup says a series has a derivable episode and an
episode with PGS, but not whether that is the same episode. So when filters are
combined, titles with several files are checked against media_file as well.
"""

import re
from dataclasses import dataclass
from typing import Annotated, Literal

from fastapi import Query
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.models import ATTENTION_STATUSES, STATUSES

SORTS = {
    "name": "t.sort_name",
    "year": "t.year",
    "files": "r.file_count",
    "attention": "r.attention_count",
    "worst": "r.worst_rank",
    "added": "r.added_at",
}
# facet -> (rollup expression, media_file condition)
ARRAY_FACETS = {
    "language": ("r.languages", "f.main_language = ANY(:language)"),
    "root": ("r.roots", "f.root = ANY(:root)"),
    "container": ("r.containers", "f.container = ANY(:container)"),
    "format": ("r.formats", "f.sub_formats && :format"),
}


@dataclass
class Filters:
    q: Annotated[str, Query(max_length=200)] = ""
    view: Literal["attention", "all", "dismissed"] = "attention"
    status: Annotated[list[str] | None, Query()] = None
    kind: Annotated[list[str] | None, Query()] = None
    language: Annotated[list[str] | None, Query()] = None
    root: Annotated[list[str] | None, Query()] = None
    container: Annotated[list[str] | None, Query()] = None
    format: Annotated[list[str] | None, Query()] = None
    has_pgs: bool | None = None
    other_name: bool = False  # only files with a subtitle that has another name

    @property
    def wanted_statuses(self) -> list[str] | None:
        if self.status:
            return [s for s in self.status if s in STATUSES]
        return ATTENTION_STATUSES if self.view == "attention" else None

    def params(self) -> dict:
        words = re.findall(r"\w+", self.q.replace("_", " "))
        escaped = re.sub(r"([\\%_])", r"\\\1", self.q.strip())
        return {
            "statuses": self.wanted_statuses,
            "kind": self.kind,
            "language": self.language,
            "root": self.root,
            "container": self.container,
            "format": self.format,
            "has_pgs": self.has_pgs,
            "tsquery": " & ".join(f"{w}:*" for w in words),
            "like": f"%{escaped}%",
        }

    def used(self, sql: str, extra: dict | None = None) -> dict:
        """Only the parameters the statement mentions."""
        values = self.params() | (extra or {})
        return {k: v for k, v in values.items() if re.search(rf"(?<!:):{k}\b", sql)}

    # Conditions on single files

    def file_conditions(self) -> list[str]:
        found = []
        if self.view == "dismissed":
            found.append("f.dismissed")
        elif self.view == "attention":
            found.append("NOT f.dismissed")
        if self.wanted_statuses is not None:
            found.append("f.status = ANY(:statuses)")
        for name, (_, condition) in ARRAY_FACETS.items():
            if getattr(self, name):
                found.append(condition)
        if self.has_pgs is not None:
            found.append("f.has_pgs = :has_pgs")
        if self.other_name:
            found.append("f.other_name")
        return found

    def _text_match(self) -> str:
        parts = ["f.path ILIKE :like"]
        if self.params()["tsquery"]:
            parts.append("f.search @@ to_tsquery('simple', :tsquery)")
        return f"({' OR '.join(parts)})"

    def search_condition(self) -> str | None:
        """A title matches by its name or by any of its paths."""
        if not self.q.strip():
            return None
        return f"""t.id IN (
            SELECT f.title_id FROM media_file f
            WHERE f.missing_since IS NULL AND {self._text_match()}
            UNION SELECT id FROM title WHERE name ILIKE :like)"""

    # Conditions on rollups, by facet so that a facet can leave itself out

    def rollup_conditions(self) -> dict[str, str]:
        found = {}
        status_column = "r.statuses" if self.view == "attention" else "r.all_statuses"
        if self.view == "dismissed":
            found["view"] = "r.dismissed_count > 0"
        if self.wanted_statuses is not None:
            found["status"] = f"{status_column} && :statuses"
        if self.kind:
            found["kind"] = "t.kind = ANY(:kind)"
        for name, (column, _) in ARRAY_FACETS.items():
            if getattr(self, name):
                found[name] = f"{column} && :{name}"
        if self.has_pgs is True:
            found["has_pgs"] = "r.has_pgs"
        elif self.has_pgs is False:
            # Some file without PGS: exact for one file, checked below for more.
            found["has_pgs"] = "(NOT r.has_pgs OR r.file_count > 1)"
        if self.other_name:
            found["other_name"] = "r.other_name"
        return found

    def title_where(self) -> str:
        conditions = list(self.rollup_conditions().values())
        if search := self.search_condition():
            conditions.append(search)
        per_file = self.file_conditions()
        if len(per_file) > 1 or self.has_pgs is False:
            conditions.append(f"""(r.file_count = 1 OR EXISTS (
                SELECT 1 FROM media_file f WHERE f.title_id = t.id
                AND f.missing_since IS NULL AND {" AND ".join(per_file)}))""")
        return " AND ".join(conditions) or "true"


def _typed(sql: str):
    """List parameters need a cast for PostgreSQL to pick text[]."""
    for name in ("statuses", "kind", "language", "root", "container", "format"):
        sql = re.sub(rf"(?<!:):{name}\b", f"CAST(:{name} AS text[])", sql)
    return text(sql)


def list_titles(s: Session, f: Filters, sort: str, desc: bool, page: int, size: int):
    direction = "DESC" if desc else "ASC"
    order = f"sort_value {direction} NULLS LAST, sort_name, id"
    where = f.title_where()
    counts = ", ".join(f"'{x}', r.n_{x.lower()}" for x in STATUSES)
    sql = f"""
        WITH hits AS MATERIALIZED (
            SELECT t.id, {SORTS[sort]} AS sort_value, t.sort_name
            FROM title t JOIN title_rollup r ON r.title_id = t.id WHERE {where}
        ), page AS (
            SELECT * FROM hits ORDER BY {order} LIMIT :size OFFSET :offset
        )
        SELECT (SELECT count(*) FROM hits) AS total, t.id, t.kind, t.name, t.year,
            r.file_count, r.pending_count, r.dismissed_count, r.attention_count,
            r.worst_status, r.languages, r.containers, r.formats, r.has_pgs, r.roots,
            r.added_at, jsonb_build_object({counts}) AS counts,
            (SELECT min(m.id) FROM media_file m WHERE m.title_id = t.id
                AND m.missing_since IS NULL AND r.file_count = 1) AS single_file_id
        FROM page JOIN title t ON t.id = page.id JOIN title_rollup r ON r.title_id = t.id
        ORDER BY page.sort_value {direction} NULLS LAST, page.sort_name, page.id
    """
    params = f.used(sql, {"size": size, "offset": (page - 1) * size})
    rows = [dict(row) for row in s.execute(_typed(sql), params).mappings()]
    if rows:
        total = rows[0]["total"]
    else:  # an empty page may lie past the end
        sql = f"""SELECT count(*) FROM title t
            JOIN title_rollup r ON r.title_id = t.id WHERE {where}"""
        total = s.scalar(_typed(sql), f.used(sql)) if page > 1 else 0
    for row in rows:
        del row["total"]
    return {"total": total, "page": page, "page_size": size, "items": rows}


def facets(s: Session, f: Filters) -> dict[str, list[dict]]:
    """Title counts per value. Each facet ignores its own filter, so that other values
    stay selectable. With combined filters a series may be counted for a value that
    only another of its episodes has.

    Titles that look alike are grouped first, because every facet reads them all."""
    conditions = f.rollup_conditions()
    base = f.search_condition() or "true"
    flags = {n: f"ok_{n}" for n in conditions}
    selected = "".join(f", ({c}) AS {flags[n]}" for n, c in conditions.items())

    def others(name: str) -> str:
        return " AND ".join(flags[n] for n in conditions if n != name) or "true"

    status_column = "statuses" if f.view == "attention" else "all_statuses"
    arrays = {"status": status_column, "language": "languages", "root": "roots",
              "container": "containers", "format": "formats"}
    parts = [
        f"SELECT '{name}' AS facet, v AS value, sum(titles)::int AS n "
        f"FROM base, unnest({column}) AS v WHERE {others(name)} GROUP BY v"
        for name, column in arrays.items()
    ]
    parts += [
        f"SELECT '{name}', {column}::text, sum(titles)::int "
        f"FROM base WHERE {others(name)} GROUP BY 2"
        for name, column in (("kind", "kind"), ("has_pgs", "has_pgs"))
    ]
    sql = f"""
        WITH base AS MATERIALIZED (
            SELECT t.kind, r.statuses, r.all_statuses, r.languages, r.roots, r.containers,
                r.formats, r.has_pgs{selected}, count(*) AS titles
            FROM title t JOIN title_rollup r ON r.title_id = t.id WHERE {base}
            GROUP BY {", ".join(str(i + 1) for i in range(8 + len(conditions)))}
        ) {" UNION ALL ".join(parts)} ORDER BY facet, n DESC, value
    """
    result: dict[str, list[dict]] = {n: [] for n in (*arrays, "kind", "has_pgs")}
    for row in s.execute(_typed(sql), f.used(sql)):
        result[row.facet].append({"value": row.value, "count": row.n})
    return result


def title_files(s: Session, title_id: int, f: Filters) -> list[dict]:
    where = " AND ".join(f.file_conditions()) or "true"
    sql = f"""
        SELECT f.id, f.path, f.season, f.episode, f.status, f.dismissed, f.main_language,
            f.sub_formats, f.container, f.size, f.scan_state, f.error,
            c.reasons -> -1 AS reason
        FROM media_file f LEFT JOIN classification c ON c.file_id = f.id
        WHERE f.title_id = :title_id AND f.missing_since IS NULL AND {where}
        ORDER BY f.season NULLS LAST, f.episode NULLS LAST, f.path
    """
    params = f.used(sql, {"title_id": title_id})
    return [dict(r) for r in s.execute(_typed(sql), params).mappings()]


def export_rows(s: Session, f: Filters):
    """One row per matching file of the matching titles, streamed."""
    where = " AND ".join([f.title_where(), *f.file_conditions()])
    sql = f"""
        SELECT t.name AS title, t.year, t.kind, f.season, f.episode, f.status,
            f.dismissed, f.main_language, f.container, array_to_string(f.sub_formats, ' ')
                AS subtitle_formats, f.duration, f.size, f.path,
            coalesce(f.error, (SELECT string_agg(x, ' ') FROM
                jsonb_array_elements_text(c.reasons) AS x)) AS reasons
        FROM media_file f JOIN title t ON t.id = f.title_id
        JOIN title_rollup r ON r.title_id = t.id
        LEFT JOIN classification c ON c.file_id = f.id
        WHERE f.missing_since IS NULL AND {where}
        ORDER BY t.sort_name, t.id, f.season NULLS LAST, f.episode NULLS LAST, f.path
    """
    return s.execute(
        _typed(sql), f.used(sql), execution_options={"yield_per": 1000}
    )
