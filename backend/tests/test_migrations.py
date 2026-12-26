import os
import sqlite3
import subprocess
import sys


def test_upgrade_and_rollback(tmp_path):
    path = tmp_path / "lab.db"
    env = dict(os.environ, DATABASE_URL=f"sqlite+aiosqlite:///{path.as_posix()}")
    for command, version in [
        ("upgrade", "head"),
        ("downgrade", "de47af914a0d"),
        ("upgrade", "head"),
    ]:
        subprocess.run(
            [sys.executable, "-m", "alembic", command, version], env=env, check=True
        )
    with sqlite3.connect(path) as db:
        assert db.execute(
            "select count(*) from prompt_templates where is_default"
        ).fetchone() == (1,)
        db.execute("select experiment_id,trace,estimated_cost from evaluation_runs")
