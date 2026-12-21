"""Schema proof: the database Django builds (manage.py migrate) must be identical to the one Alembic built.

Compares, for every application table: columns (type, nullability, default), every constraint (name + full
definition from pg_get_constraintdef) and every index (name + pg_get_indexdef), plus serial sequences.
Usage: python schema_diff.py <alembic_db_url> <django_db_url>   (exit code 1 on any difference)
"""
import sys

import psycopg

SKIP_PREFIXES = ("django_", "auth_")
SKIP_TABLES = {"alembic_version"}


def snapshot(url: str) -> dict:
    with psycopg.connect(url) as conn:
        cur = conn.cursor()
        tables = [r[0] for r in cur.execute(
            "SELECT tablename FROM pg_tables WHERE schemaname='public' ORDER BY 1") if
            not r[0].startswith(SKIP_PREFIXES) and r[0] not in SKIP_TABLES]
        snap = {}
        for t in tables:
            cols = cur.execute("""SELECT column_name, data_type, udt_name, is_nullable, column_default
                                  FROM information_schema.columns WHERE table_schema='public' AND table_name=%s
                                  ORDER BY column_name""", (t,)).fetchall()
            cons = cur.execute("""SELECT conname, pg_get_constraintdef(oid) FROM pg_constraint
                                  WHERE conrelid = %s::regclass ORDER BY conname""", (t,)).fetchall()
            idx = cur.execute("""SELECT indexname, indexdef FROM pg_indexes WHERE schemaname='public' AND tablename=%s
                                 ORDER BY indexname""", (t,)).fetchall()
            snap[t] = {"columns": cols, "constraints": cons, "indexes": idx}
        snap["__sequences__"] = cur.execute(
            "SELECT sequence_name, data_type FROM information_schema.sequences ORDER BY 1").fetchall()
        return snap


def diff(a: dict, b: dict) -> list[str]:
    out = []
    for t in sorted(set(a) | set(b)):
        if t not in a or t not in b:
            out.append(f"table {t}: only in {'alembic' if t in a else 'django'}")
            continue
        if t == "__sequences__":
            if a[t] != b[t]:
                out.append(f"sequences differ: alembic={a[t]} django={b[t]}")
            continue
        for part in ("columns", "constraints", "indexes"):
            sa, sb = set(a[t][part]), set(b[t][part])
            for x in sorted(sa - sb, key=str):
                out.append(f"{t} {part} only in alembic: {x}")
            for x in sorted(sb - sa, key=str):
                out.append(f"{t} {part} only in django:  {x}")
    return out


if __name__ == "__main__":
    a, b = snapshot(sys.argv[1]), snapshot(sys.argv[2])
    problems = diff(a, b)
    print("\n".join(problems) if problems else f"IDENTICAL: {len(a) - 1} tables")
    sys.exit(1 if problems else 0)
