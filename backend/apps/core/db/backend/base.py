"""PostgreSQL backend = Django's own, with schema rules matching the existing Wild Hound database:

- constraint names follow the original convention: pk_<table>, fk_<table>_<column>_<referred table>
- foreign keys are checked immediately (NOT DEFERRABLE), as before, instead of Django's deferred default
- RestrictForeignKey renders ON DELETE RESTRICT; CascadeUpdateForeignKey adds ON UPDATE CASCADE
"""
from django.db.backends.postgresql import base, operations, schema


class DatabaseOperations(operations.DatabaseOperations):
    def deferrable_sql(self):
        return ""


class DatabaseSchemaEditor(schema.DatabaseSchemaEditor):
    sql_create_column_inline_fk = "CONSTRAINT %(name)s REFERENCES %(to_table)s(%(to_column)s)%(on_delete_db)s%(deferrable)s"
    sql_delete_fk = "ALTER TABLE %(table)s DROP CONSTRAINT %(name)s"

    def _fk_constraint_name(self, model, field, suffix):
        target = field.target_field.model._meta.db_table
        return self.quote_name(f"fk_{model._meta.db_table}_{field.column}_{target}")

    def _create_like_index_sql(self, model, field):
        return None  # the original schema has no extra *_like (text_pattern_ops) indexes

    def _create_on_delete_sql(self, model, field):
        on_update = f" ON UPDATE {field.db_on_update}" if getattr(field, "db_on_update", None) else ""
        if getattr(field, "db_restrict", False):
            return on_update + " ON DELETE RESTRICT"
        return on_update + super()._create_on_delete_sql(model, field)

    def _iter_column_sql(self, column_db_type, params, model, field, *args, **kwargs):
        for part in super()._iter_column_sql(column_db_type, params, model, field, *args, **kwargs):
            if part == "PRIMARY KEY":
                yield f"CONSTRAINT {self.quote_name('pk_' + model._meta.db_table)} PRIMARY KEY"
            else:
                yield part

    def table_sql(self, model):
        self._pk_table = model._meta.db_table
        try:
            return super().table_sql(model)
        finally:
            self._pk_table = None

    def _pk_constraint_sql(self, columns):
        sql = super()._pk_constraint_sql(columns)
        table = getattr(self, "_pk_table", None)
        return f"CONSTRAINT {self.quote_name('pk_' + table)} {sql}" if table else sql


class DatabaseWrapper(base.DatabaseWrapper):
    SchemaEditorClass = DatabaseSchemaEditor
    ops_class = DatabaseOperations
