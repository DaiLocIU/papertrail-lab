"""Job orchestration. There are no provider SDK or database imports here."""
import hashlib
from dataclasses import dataclass
from uuid import uuid4


@dataclass
class RunReport:
    run_id: str
    added: int = 0
    updated: int = 0
    skipped: int = 0
    failed: int = 0


def sync_articles(source, render, index, state, output_dir, limit, log_error):
    """Materialize Markdown and, if an index is configured, sync only changed files."""
    report = RunReport(str(uuid4()))
    processed = 0
    try:
        output_dir.mkdir(parents=True, exist_ok=True)
        for article in source.articles(limit):
            processed += 1
            try:
                markdown = render(article).encode("utf-8")
                target = output_dir / article.filename
                existed = target.is_file()
                changed_on_disk = not existed or target.read_bytes() != markdown
                if changed_on_disk:
                    target.write_bytes(markdown)
                if index is None:
                    status = "updated" if existed else "added"
                    if not changed_on_disk:
                        status = "skipped"
                else:
                    digest = hashlib.sha256(markdown).hexdigest()
                    prior = state.get(article.key)
                    if prior and prior[0] == digest:
                        status = "skipped"
                    else:
                        remote = index.upload(target, display_name=f"{target.stem}-{digest[:12]}.md")
                        state.save(article.key, digest, remote, prior[1] if prior else None)
                        status = "updated" if prior else "added"
                setattr(report, status, getattr(report, status) + 1)
            except Exception as error:
                report.failed += 1
                log_error(report.run_id, f"article {article.key}", error)
        if processed < limit:
            report.failed += 1
            log_error(report.run_id, f"source returned {processed}/{limit} articles", ValueError())
    except Exception as error:
        report.failed += 1
        log_error(report.run_id, "source", error)
    if index is not None:
        try:
            pending = state.pending_cleanup()
        except Exception as error:
            pending = []
            report.failed += 1
            log_error(report.run_id, "read cleanup state", error)
        for remote in pending:
            try:
                index.delete(remote)
                state.mark_cleaned(remote)
            except Exception as error:
                report.failed += 1
                log_error(report.run_id, "remove superseded document", error)
    return report
