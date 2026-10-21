"""Use the same saved scope from a future desktop/backend worker.

First configure courses using unitflow-course-sync configure. No credentials
belong in this script. This example never opens an authentication page.
"""
import json

from unitflow.adapters.edimension import ScanRunner, Settings, SyncJob


def main():
    settings = Settings(interactive=False)
    job = SyncJob.load(settings.data_dir / "sync-job.json")
    result = ScanRunner(settings, job).run_once()
    print(json.dumps(result.record, ensure_ascii=False))
    return 0 if result.report.status == "SUCCEEDED" else 1


if __name__ == "__main__":
    raise SystemExit(main())
