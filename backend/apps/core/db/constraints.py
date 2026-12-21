"""CHECK constraint written as literal SQL, so Django keeps the existing constraint text and name unchanged."""
from django.db.models.constraints import BaseConstraint


class RawCheck(BaseConstraint):
    def __init__(self, *, sql: str, name: str):
        super().__init__(name=name)
        self.sql = sql

    def constraint_sql(self, model, schema_editor):
        return f"CONSTRAINT {schema_editor.quote_name(self.name)} CHECK ({self.sql})"

    def create_sql(self, model, schema_editor):
        table = schema_editor.quote_name(model._meta.db_table)
        return f"ALTER TABLE {table} ADD {self.constraint_sql(model, schema_editor)}"

    def remove_sql(self, model, schema_editor):
        table = schema_editor.quote_name(model._meta.db_table)
        return f"ALTER TABLE {table} DROP CONSTRAINT {schema_editor.quote_name(self.name)}"

    def validate(self, model, instance, exclude=None, using=None):
        """Enforced by PostgreSQL; a violating save raises IntegrityError (as it did before the migration)."""
        return None

    def __eq__(self, other):
        return isinstance(other, RawCheck) and other.name == self.name and other.sql == self.sql

    def __hash__(self):
        return hash((self.name, self.sql))

    def deconstruct(self):
        path, args, kwargs = super().deconstruct()
        kwargs["sql"] = self.sql
        return path, args, kwargs
