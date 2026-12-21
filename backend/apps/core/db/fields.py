"""Field types and helpers that let Django manage the existing Wild Hound PostgreSQL schema exactly as it is.

- UUIDStrField: a native `uuid` column that reads back as a plain string (the API contract uses string ids).
- BigSerialField: a `bigserial` primary key (sequence-backed), as the existing log tables use, instead of
  Django's identity column.
- DbSQL: a database-side default written as literal SQL (`now()`, `gen_random_uuid()`, `'{}'::jsonb`, ...).
- RestrictForeignKey: a foreign key with `ON DELETE RESTRICT` enforced by the database.
- DB_CASCADE / DB_SET_NULL: on_delete handlers for Django 5.2 LTS meaning "the database does it" (ON DELETE CASCADE /
  ON DELETE SET NULL in the constraint, rendered by apps/core/db/backend). Django itself collects nothing, exactly
  like Django 6.1's models.DB_CASCADE / models.DB_SET_NULL, so the schema stays identical.
"""
import uuid

from django.db import models
from django.db.models import Expression
from django.utils.deconstruct import deconstructible


def DB_CASCADE(collector, field, sub_objs, using):
    """ON DELETE CASCADE, done by PostgreSQL."""


def DB_SET_NULL(collector, field, sub_objs, using):
    """ON DELETE SET NULL, done by PostgreSQL."""


DB_CASCADE.db_sql = "CASCADE"
DB_SET_NULL.db_sql = "SET NULL"


def new_uuid() -> str:
    return str(uuid.uuid4())


class UUIDStrField(models.UUIDField):
    def from_db_value(self, value, expression, connection):
        return None if value is None else str(value)

    def to_python(self, value):
        value = super().to_python(value)
        return None if value is None else str(value)


class BigSerialField(models.BigAutoField):
    def db_type(self, connection):
        return "bigserial"

    def rel_db_type(self, connection):
        return "bigint"

    def db_type_suffix(self, connection):
        return None  # no GENERATED ... AS IDENTITY: the serial sequence supplies the value


@deconstructible(path="apps.core.db.fields.DbSQL")
class DbSQL(Expression):
    """Literal SQL used as a column's DEFAULT (db_default=DbSQL("now()"))."""

    allowed_default = True

    def __init__(self, sql: str):
        super().__init__(output_field=models.Field())
        self.sql = sql

    def as_sql(self, compiler, connection):
        return self.sql, []

    def __repr__(self):
        return f"DbSQL({self.sql!r})"


class CascadeUpdateForeignKey(models.ForeignKey):
    """Foreign key to a natural key (skill slug, milestone key) that also has ON UPDATE CASCADE, so renaming the
    key in the database updates every reference."""

    db_on_update = "CASCADE"


class RestrictForeignKey(models.ForeignKey):
    """ON DELETE RESTRICT in the database; Django itself does nothing on delete (the database refuses).
    on_update_cascade=True adds ON UPDATE CASCADE."""

    db_restrict = True

    def __init__(self, *args, on_update_cascade: bool = False, **kwargs):
        kwargs["on_delete"] = models.DO_NOTHING
        self.on_update_cascade = on_update_cascade
        if on_update_cascade:
            self.db_on_update = "CASCADE"
        super().__init__(*args, **kwargs)

    def deconstruct(self):
        name, path, args, kwargs = super().deconstruct()
        kwargs.pop("on_delete", None)
        if self.on_update_cascade:
            kwargs["on_update_cascade"] = True
        return name, path, args, kwargs
