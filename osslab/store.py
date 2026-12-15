from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pandas as pd

from .common import ROOT, write_json


def store(dataset: dict) -> Path:
    path = ROOT / "data" / "analysis.sqlite"
    path.parent.mkdir(parents=True, exist_ok=True)
    commits = dataset["git"]["commits"]
    with sqlite3.connect(path) as conn:
        conn.executescript("""
        CREATE TABLE IF NOT EXISTS commits (
          sha TEXT PRIMARY KEY, author TEXT, author_email TEXT,
          authored_at TEXT, committed_at TEXT, parents TEXT, subject TEXT);
        CREATE TABLE IF NOT EXISTS issues (
          number INTEGER PRIMARY KEY, title TEXT, state TEXT, created_at TEXT,
          updated_at TEXT, closed_at TEXT, html_url TEXT, comments INTEGER,
          author TEXT, labels TEXT);
        CREATE TABLE IF NOT EXISTS pull_requests (
          number INTEGER PRIMARY KEY, title TEXT, state TEXT, created_at TEXT,
          updated_at TEXT, closed_at TEXT, html_url TEXT, comments INTEGER,
          author TEXT, labels TEXT);
        """)
        # 数据库中的重建只影响生成的分析表，不删除文件或目录。
        for table in ("commits", "issues", "pull_requests"):
            conn.execute(f"DELETE FROM {table}")
        conn.executemany("INSERT INTO commits VALUES (?,?,?,?,?,?,?)", [
            (r["sha"], r["author"], r["author_email"], r["authored_at"], r["committed_at"],
             json.dumps(r["parents"]), r["subject"]) for r in commits])
        for table in ("issues", "pull_requests"):
            conn.executemany(f"INSERT INTO {table} VALUES (?,?,?,?,?,?,?,?,?,?)", [
                (r["number"], r["title"], r["state"], r["created_at"], r["updated_at"],
                 r["closed_at"], r["html_url"], r["comments"], r["author"], json.dumps(r["labels"]))
                for r in dataset["community"][table]])
        for table in ("commits", "issues", "pull_requests"):
            pd.read_sql_query(f"SELECT * FROM {table}", conn).to_csv(
                ROOT / "data" / f"{table}.csv", index=False, encoding="utf-8-sig")
    return path


def relational_demo(path: Path) -> dict:
    """今年课前安装的 coddpiece：在同一提交表上验证关系代数与 SQL 等价。"""
    from coddpiece import Engine
    with sqlite3.connect(path) as conn:
        rows = conn.execute("SELECT sha, author, committed_at FROM commits ORDER BY sha LIMIT 30").fetchall()
        demo = sqlite3.connect(":memory:")
        engine = Engine(demo)
        # 教学演示使用内存关系，30 条仅为演示样本，不用于总体统计。
        relation = engine.create("commit_demo", {"sha": str, "author": str, "committed_at": str}, rows=rows)
        author = rows[0][1]
        query = relation.select(relation.author == author).project("sha", "author")
        actual = sorted(query.collect())
        demo.close()
        expected = sorted(set(conn.execute("SELECT sha, author FROM commits WHERE author=? AND sha IN (SELECT sha FROM commits ORDER BY sha LIMIT 30)", (author,)).fetchall()))
        if actual != expected:
            raise AssertionError("关系代数与参数化 SQL 结果不一致")
        result = {"sample_size": len(rows), "selected_author": author, "rows": actual,
                  "sql_equivalent": True, "operation": "选择 select → 投影 project → collect",
                  "note": "演示表固定取 SHA 排序前 30 条，不代表贡献排行。"}
        write_json(ROOT / "reports" / "relational_demo.json", result)
        return result
