"""SQLite history of clips. Images live as PNG files next to the database."""
import hashlib
import os
import sqlite3
import time


def content_hash(kind, data):
    """Identity of a clip's content: copying the same thing again finds the old entry."""
    h = hashlib.sha1(("image" if kind == "image" else "text").encode() + b"\0")
    h.update(data if isinstance(data, (bytes, bytearray)) else data.encode("utf-8", "surrogatepass"))
    return h.hexdigest()

SCHEMA = """
CREATE TABLE IF NOT EXISTS clips (
    id INTEGER PRIMARY KEY,
    kind TEXT NOT NULL,           -- text | link | color | image | files
    text TEXT,                    -- the text, the link, the color, or file paths (one per line)
    html TEXT,                    -- rich-text version, when the source app offered one
    image TEXT,                   -- PNG file name for images
    width INTEGER, height INTEGER,
    hash TEXT NOT NULL UNIQUE,    -- the same content copied again bumps the old entry instead of duplicating
    source_exe TEXT, source_app TEXT,
    created REAL NOT NULL,
    used REAL NOT NULL,           -- last copied or pasted; the list is sorted by this
    uses INTEGER NOT NULL DEFAULT 0,
    pinned INTEGER NOT NULL DEFAULT 0,
    title TEXT                    -- optional name for pinned snippets
);
CREATE INDEX IF NOT EXISTS clips_used ON clips(used);
"""
FILTERS = {"All": "", "Pinned": "pinned = 1", "Text": "kind IN ('text', 'color')", "Links": "kind = 'link'",
           "Images": "kind = 'image'", "Files": "kind = 'files'"}


class Store:
    def __init__(self, folder):
        os.makedirs(os.path.join(folder, "images"), exist_ok=True)
        self.folder = folder
        self.images = os.path.join(folder, "images")
        self.db = sqlite3.connect(os.path.join(folder, "clips.db"))
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)

    def add(self, kind, text, html, image, size, digest, source_exe, source_app):
        """Insert a clip, or bump the existing one with the same content. Returns (id, is_new)."""
        now = time.time()
        row = self.db.execute("SELECT id FROM clips WHERE hash = ?", (digest,)).fetchone()
        if row:
            if source_app:
                self.db.execute("UPDATE clips SET used = ?, source_exe = ?, source_app = ? WHERE id = ?",
                                (now, source_exe, source_app, row["id"]))
            else:
                self.db.execute("UPDATE clips SET used = ? WHERE id = ?", (now, row["id"]))
            self.db.commit()
            return row["id"], False
        w, h = size or (None, None)
        cur = self.db.execute(
            "INSERT INTO clips (kind, text, html, image, width, height, hash, source_exe, source_app, created, used)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (kind, text, html, image, w, h, digest, source_exe, source_app, now, now))
        self.db.commit()
        return cur.lastrowid, True

    def exists(self, digest):
        return self.db.execute("SELECT 1 FROM clips WHERE hash = ?", (digest,)).fetchone() is not None

    def get(self, clip_id):
        row = self.db.execute("SELECT * FROM clips WHERE id = ?", (clip_id,)).fetchone()
        return dict(row) if row else None

    def items(self, filt="All", query="", limit=400):
        where, args = [], []
        if FILTERS.get(filt):
            where.append(FILTERS[filt])
        for word in query.split():
            where.append("(text LIKE ? OR title LIKE ? OR source_app LIKE ?)")
            args += [f"%{word}%"] * 3
        sql = ("SELECT id, kind, substr(text, 1, 600) AS text, image, width, height, source_app, used, uses,"
               " pinned, title, length(text) AS size FROM clips")
        if where:
            sql += " WHERE " + " AND ".join(where)
        sql += " ORDER BY used DESC LIMIT ?"
        return [dict(r) for r in self.db.execute(sql, (*args, limit))]

    def count(self):
        return self.db.execute("SELECT COUNT(*) FROM clips").fetchone()[0]

    def touch(self, clip_id):
        self.db.execute("UPDATE clips SET used = ?, uses = uses + 1 WHERE id = ?", (time.time(), clip_id))
        self.db.commit()

    def set_pinned(self, clip_id, pinned):
        self.db.execute("UPDATE clips SET pinned = ? WHERE id = ?", (int(pinned), clip_id))
        self.db.commit()

    def set_title(self, clip_id, title):
        self.db.execute("UPDATE clips SET title = ? WHERE id = ?", (title or None, clip_id))
        self.db.commit()

    def set_text(self, clip_id, text, kind):
        """Editing a clip's text drops its rich version, since the HTML no longer matches."""
        digest = content_hash(kind, text)
        other = self.db.execute("SELECT id FROM clips WHERE hash = ? AND id != ?", (digest, clip_id)).fetchone()
        if other:  # the edit made it identical to another clip: keep this one
            self.delete(other["id"])
        self.db.execute("UPDATE clips SET text = ?, html = NULL, kind = ?, hash = ? WHERE id = ?",
                        (text, kind, digest, clip_id))
        self.db.commit()

    def delete(self, clip_id):
        row = self.get(clip_id)
        self.db.execute("DELETE FROM clips WHERE id = ?", (clip_id,))
        self.db.commit()
        if row and row["image"]:
            self._remove_image(row["image"])

    def clear(self):
        """Forget everything except pinned clips."""
        imgs = [r["image"] for r in self.db.execute("SELECT image FROM clips WHERE pinned = 0 AND image IS NOT NULL")]
        self.db.execute("DELETE FROM clips WHERE pinned = 0")
        self.db.commit()
        for name in imgs:
            self._remove_image(name)

    def prune(self, max_items, max_days):
        """Drop unpinned clips beyond the size limit or older than the age limit."""
        doomed = []
        if max_days:
            doomed += [r["id"] for r in self.db.execute(
                "SELECT id FROM clips WHERE pinned = 0 AND used < ?", (time.time() - max_days * 86400,))]
        if max_items:
            doomed += [r["id"] for r in self.db.execute(
                "SELECT id FROM clips WHERE pinned = 0 ORDER BY used DESC LIMIT -1 OFFSET ?", (max_items,))]
        for clip_id in set(doomed):
            self.delete(clip_id)
        return len(set(doomed))

    def image_path(self, name):
        return os.path.join(self.images, name)

    def _remove_image(self, name):
        if self.db.execute("SELECT 1 FROM clips WHERE image = ?", (name,)).fetchone():
            return
        try:
            os.remove(self.image_path(name))
        except OSError:
            pass
