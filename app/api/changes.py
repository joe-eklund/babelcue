"""What the scans found, newest first."""

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.models import ATTENTION_STATUSES

# The status after a change is the one before the file's next change, or else today's.
_FROM = """
    FROM scan_change c
    LEFT JOIN media_file f ON f.id = c.file_id
    LEFT JOIN media_file old ON old.id = c.old_file_id
    LEFT JOIN title t ON t.id = f.title_id
    LEFT JOIN LATERAL (
        SELECT n.id, n.status_before FROM scan_change n
        WHERE n.id > c.id AND (n.file_id = c.file_id OR n.old_file_id = c.file_id)
        ORDER BY n.id LIMIT 1
    ) next ON true
"""
_SELECT = f"""
    SELECT c.id, c.run_id, c.kind, c.file_id, c.old_file_id, c.old_size, c.size,
        c.video_changed, c.subtitles, c.root, c.files, r.started_at AS found_at,
        f.path, f.season, f.episode, t.name, t.year, old.path AS old_path,
        c.status_before AS before,
        CASE WHEN c.kind = 'gone' THEN NULL
             WHEN next.id IS NOT NULL THEN next.status_before ELSE f.status END AS after,
        coalesce(c.kind <> 'gone' AND next.id IS NULL AND f.scan_state = 'pending', false)
            AS checking
    {_FROM} JOIN scan_run r ON r.id = c.run_id
"""
_WANTED = """
    WHERE NOT :attention OR (c.kind <> 'gone' AND next.id IS NULL AND NOT f.dismissed
        AND f.scan_state <> 'pending' AND f.status = ANY(:statuses))
"""


def list_changes(s: Session, attention: bool, page: int, page_size: int) -> dict:
    wanted = {"attention": attention, "statuses": ATTENTION_STATUSES}
    items = [dict(r) for r in s.execute(
        text(f"{_SELECT} {_WANTED} ORDER BY c.run_id DESC, c.id LIMIT :size OFFSET :skip"),
        wanted | {"size": page_size, "skip": (page - 1) * page_size},
    ).mappings()]
    runs: dict[int, dict] = {}
    for run_id, kind, n in s.execute(
        text("SELECT run_id, kind, count(*) FROM scan_change WHERE run_id = ANY(:ids) "
             "GROUP BY run_id, kind"),
        {"ids": list({i["run_id"] for i in items})},
    ):
        runs.setdefault(run_id, {})[kind] = n
    return {
        "total": s.scalar(text(f"SELECT count(*) {_FROM} {_WANTED}"), wanted),
        "items": items,
        "runs": runs,
    }


def of_file(s: Session, file_id: int) -> list[dict]:
    return [dict(r) for r in s.execute(
        text(f"{_SELECT} WHERE c.file_id = :id OR c.old_file_id = :id "
             "ORDER BY c.id DESC LIMIT 20"),
        {"id": file_id},
    ).mappings()]
