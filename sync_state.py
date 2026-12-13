"""SQLite checkpoint scoped to one vector store and immutable article identity."""
import sqlite3


class SyncState:
    def __init__(self, path, namespace):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.namespace = namespace
        self.db = sqlite3.connect(path)
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS articles (
                namespace TEXT NOT NULL,
                article_id INTEGER NOT NULL,
                locale TEXT NOT NULL,
                digest TEXT NOT NULL,
                document_name TEXT NOT NULL,
                PRIMARY KEY (namespace, article_id, locale)
            );
            CREATE TABLE IF NOT EXISTS obsolete (
                namespace TEXT NOT NULL,
                document_name TEXT NOT NULL,
                PRIMARY KEY (namespace, document_name)
            );
        """)

    def get(self, key):
        return self.db.execute(
            "SELECT digest, document_name FROM articles WHERE namespace=? AND article_id=? AND locale=?",
            (self.namespace, *key),
        ).fetchone()

    def save(self, key, digest, remote, prior=None):
        with self.db:
            self.db.execute(
                """INSERT INTO articles VALUES (?, ?, ?, ?, ?)
                ON CONFLICT (namespace, article_id, locale)
                DO UPDATE SET digest=excluded.digest, document_name=excluded.document_name""",
                (self.namespace, *key, digest, remote),
            )
            if prior and prior != remote:
                self.db.execute("INSERT OR IGNORE INTO obsolete VALUES (?, ?)", (self.namespace, prior))

    def pending_cleanup(self):
        return [row[0] for row in self.db.execute(
            "SELECT document_name FROM obsolete WHERE namespace=? ORDER BY document_name",
            (self.namespace,),
        )]

    def mark_cleaned(self, remote):
        with self.db:
            self.db.execute("DELETE FROM obsolete WHERE namespace=? AND document_name=?", (self.namespace, remote))

    def close(self):
        self.db.close()
