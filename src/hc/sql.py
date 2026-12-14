"""SQL 파일 하나를 DuckDB로 실행해 결과 표를 출력한다.

사용 예)  uv run python -m hc.sql sql/day11_hosp.sql
"""
import sys
from pathlib import Path

import duckdb


def main(argv=None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    args = sys.argv[1:] if argv is None else argv
    if not args:
        print("사용법: uv run python -m hc.sql 파일.sql", file=sys.stderr)
        return 2
    query = Path(args[0]).read_text(encoding="utf-8")
    duckdb.sql(query).show(max_rows=40)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())