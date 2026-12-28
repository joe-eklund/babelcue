"""What the scans found, newest scan first. Episodes of a series with the same kind of change
are one row, the largest first. The list has only the first rows of each scan, because one
scan can find thousands."""

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.models import ATTENTION_STATUSES

ROWS_PER_SCAN = 10  # in the list of scans

# The status after a change is the one before the file's next change, or else today's.
_CHANGES = """
    SELECT c.id, c.run_id, c.kind, c.file_id, c.old_file_id, c.old_size, c.size,
        c.video_changed, c.subtitles, c.root, c.files, r.started_at AS found_at,
        f.path, f.season, f.episode, f.title_id, t.name, t.year, old.path AS old_path,
        c.status_before AS before,
        CASE WHEN c.kind = 'gone' THEN NULL
             WHEN next.id IS NOT NULL THEN next.status_before ELSE f.status END AS after,
        coalesce(c.kind <> 'gone' AND next.id IS NULL AND f.scan_state = 'pending', false)
            AS checking
    FROM scan_change c
    JOIN scan_run r ON r.id = c.run_id
    LEFT JOIN media_file f ON f.id = c.file_id
    LEFT JOIN media_file old ON old.id = c.old_file_id
    LEFT JOIN title t ON t.id = f.title_id
    LEFT JOIN LATERAL (
        SELECT n.id, n.status_before FROM scan_change n
        WHERE n.id > c.id AND (n.file_id = c.file_id OR n.old_file_id = c.file_id)
        ORDER BY n.id LIMIT 1
    ) next ON true
"""
# Only a file's newest change, because the status is today's.
_ATTENTION = """
    c.kind <> 'gone' AND NOT f.dismissed AND f.scan_state <> 'pending'
    AND f.missing_since IS NULL AND f.status = ANY(:statuses)
    AND NOT EXISTS (SELECT 1 FROM scan_change n WHERE n.file_id = c.file_id AND n.id > c.id)
"""


def _wanted(attention: bool) -> tuple[str, dict]:
    return (_ATTENTION, {"statuses": ATTENTION_STATUSES}) if attention else ("true", {})


def _rows(s: Session, run_id: int, attention: bool, limit: int, skip: int) -> dict:
    wanted, params = _wanted(attention)
    groups = s.execute(text(f"""
        SELECT min(c.id) AS id, c.kind, CASE WHEN f.episode IS NOT NULL THEN f.title_id END
                AS title_id, count(*) AS files,
            count(*) OVER () AS total, sum(count(*)) OVER () AS total_files
        FROM scan_change c LEFT JOIN media_file f ON f.id = c.file_id
        WHERE c.run_id = :run AND {wanted}
        GROUP BY c.kind, 3, CASE WHEN f.episode IS NULL THEN c.id END
        ORDER BY count(*) DESC, 1 LIMIT :limit OFFSET :skip
    """), params | {"run": run_id, "limit": limit, "skip": skip}).all()
    single = {r["id"]: dict(r) for r in s.execute(
        text(f"{_CHANGES} WHERE c.id = ANY(:ids)"),
        {"ids": [g.id for g in groups if g.files == 1]},
    ).mappings()}
    series: dict[tuple, dict] = {
        (g.kind, g.title_id): {
            "id": g.id, "kind": g.kind, "title_id": g.title_id, "episodes": g.files,
            "statuses": {}, "checking": 0,
        }
        for g in groups if g.files > 1
    }
    # Of a file that is gone, only the status before is known.
    for r in s.execute(
        text(f"""
            SELECT kind, title_id, name, year, checking,
                CASE WHEN kind = 'gone' THEN before ELSE after END AS status, count(*) AS n
            FROM ({_CHANGES} WHERE c.run_id = :run AND f.episode IS NOT NULL
                  AND f.title_id = ANY(:titles) AND {wanted}) AS found
            GROUP BY 1, 2, 3, 4, 5, 6
        """),
        params | {"run": run_id, "titles": sorted({title for _, title in series})},
    ) if series else ():
        if row := series.get((r.kind, r.title_id)):
            row |= {"name": r.name, "year": r.year}
            if r.checking:
                row["checking"] += r.n
            elif r.status:
                row["statuses"][r.status] = row["statuses"].get(r.status, 0) + r.n
    return {
        "rows": [single.get(g.id) or series[g.kind, g.title_id] for g in groups],
        "total": groups[0].total if groups else 0,
        "files": int(groups[0].total_files) if groups else 0,
    }


def _heads(s: Session, run_ids: list[int]) -> list[dict]:
    heads = {r.id: {"run_id": r.id, "found_at": r.started_at, "counts": {}} for r in s.execute(
        text("SELECT id, started_at FROM scan_run WHERE id = ANY(:ids) ORDER BY id DESC"),
        {"ids": run_ids})}
    for run_id, kind, n in s.execute(
        text("SELECT run_id, kind, count(*) FROM scan_change WHERE run_id = ANY(:ids) "
             "GROUP BY run_id, kind"), {"ids": run_ids}):
        heads[run_id]["counts"][kind] = n
    return list(heads.values())


def list_scans(s: Session, attention: bool, page: int, page_size: int) -> dict:
    wanted, params = _wanted(attention)
    runs = s.execute(text(f"""
        SELECT run_id, count(*) OVER () AS total FROM (
            SELECT DISTINCT c.run_id FROM scan_change c
            LEFT JOIN media_file f ON f.id = c.file_id WHERE {wanted}) AS found
        ORDER BY run_id DESC LIMIT :size OFFSET :skip
    """), params | {"size": page_size, "skip": (page - 1) * page_size}).all()
    return {
        "total": runs[0].total if runs else 0,
        "scans": [
            head | _rows(s, head["run_id"], attention, ROWS_PER_SCAN, 0)
            for head in _heads(s, [r.run_id for r in runs])
        ],
    }


def one_scan(s: Session, run_id: int, attention: bool, page: int, page_size: int) -> dict | None:
    heads = _heads(s, [run_id])
    return heads[0] | _rows(
        s, run_id, attention, page_size, (page - 1) * page_size) if heads else None


def episodes(s: Session, run_id: int, title_id: int, kind: str, attention: bool) -> list[dict]:
    """The files behind one row for a series."""
    wanted, params = _wanted(attention)
    return [dict(r) for r in s.execute(
        text(f"{_CHANGES} WHERE c.run_id = :run AND f.title_id = :title AND c.kind = :kind "
             f"AND f.episode IS NOT NULL AND {wanted} ORDER BY f.season, f.episode, c.id"),
        params | {"run": run_id, "title": title_id, "kind": kind},
    ).mappings()]


def of_file(s: Session, file_id: int) -> list[dict]:
    return [dict(r) for r in s.execute(
        text(f"{_CHANGES} WHERE c.file_id = :id OR c.old_file_id = :id "
             "ORDER BY c.id DESC LIMIT 20"),
        {"id": file_id},
    ).mappings()]
