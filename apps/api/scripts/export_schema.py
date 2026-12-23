from __future__ import annotations

import sys
from pathlib import Path

from sqlalchemy.dialects import postgresql
from sqlalchemy.schema import CreateIndex, CreateTable, Table

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.models import Base  # noqa: E402

SUPPORT_SQL = """-- Support objects that are not expressible as ORM metadata.
create or replace function set_updated_at()
returns trigger
language plpgsql
as $$
begin
  new.updated_at = now();
  return new;
end;
$$;
"""


def render_schema() -> str:
    dialect = postgresql.dialect()

    def render_table(table: Table) -> list[str]:
        statements = [str(CreateTable(table).compile(dialect=dialect)).rstrip() + ";"]
        statements.extend(
            f"comment on column {table.fullname}.{column.name} is '{column.comment}';"
            for column in table.columns
            if column.comment
        )
        statements.extend(
            str(CreateIndex(index).compile(dialect=dialect)).rstrip() + ";"
            for index in sorted(table.indexes, key=lambda item: item.name or "")
        )
        return statements

    lines: list[str] = [
        "-- Generated from app/models/*.py. Do not edit table DDL by hand.",
        SUPPORT_SQL.rstrip(),
        "",
    ]
    for table in Base.metadata.sorted_tables:
        lines.extend(render_table(table))
        lines.append("")
    return "\n\n".join(line for line in lines if line)


def main() -> None:
    print(render_schema())


if __name__ == "__main__":
    main()