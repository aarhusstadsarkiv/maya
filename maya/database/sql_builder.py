"""Build parameterized statements for single-table CRUD operations."""


def _identifier(name: str) -> str:
    if not name.isidentifier():
        raise ValueError(f"Invalid SQL identifier: {name!r}")
    # SQLite can interpret a double-quoted unknown column as a string literal.
    return f"[{name}]"


def _where(filters: dict, prefix: str = "") -> str:
    if not filters:
        raise ValueError("An update or delete requires a filter")
    return " AND ".join(f"{_identifier(key)} = :{prefix}{key}" for key in filters)


class SQLBuilder:
    def __init__(self, table_name: str = ""):
        self.table_name = table_name
        self.values: dict = {}
        if not table_name:
            raise ValueError("Table name is not set")
        self._table = _identifier(table_name)

    def build_insert(self, insert_values: dict) -> str:
        self.values = insert_values
        columns = ", ".join(_identifier(key) for key in insert_values)
        placeholders = ", ".join(f":{key}" for key in insert_values)
        return f"INSERT INTO {self._table} ({columns}) VALUES ({placeholders})"

    def build_select(
        self, columns: list | None = None, filters: dict | None = None, order_by: list | None = None, limit_offset: tuple = ()
    ) -> str:
        self.values = filters or {}
        projection = ", ".join(_identifier(key) if key != "*" else "*" for key in columns) if columns else "*"
        query = f"SELECT {projection} FROM {self._table}"
        if filters:
            query += " WHERE " + _where(filters)
        if order_by:
            clauses = []
            for name, direction in order_by:
                if direction.upper() not in ("ASC", "DESC"):
                    raise ValueError("Sort direction must be ASC or DESC")
                clauses.append(f"{_identifier(name)} {direction}")
            query += " ORDER BY " + ", ".join(clauses)
        if limit_offset:
            limit, offset = limit_offset
            if type(limit) is not int or type(offset) is not int:
                raise ValueError("Limit and offset must be integers")
            query += f" LIMIT {limit} OFFSET {offset}"
        return query

    def build_count(self, column: str, filters: dict) -> str:
        self.values = filters
        target = "*" if column == "*" else _identifier(column)
        query = f"SELECT COUNT({target}) AS num_rows FROM {self._table}"
        return query + " WHERE " + _where(filters) if filters else query

    def build_update(self, update_values: dict, filters: dict) -> str:
        if not update_values:
            raise ValueError("An update requires at least one value")
        self.values = {f"set_{key}": value for key, value in update_values.items()}
        self.values.update({f"where_{key}": value for key, value in filters.items()})
        assignments = ", ".join(f"{_identifier(key)} = :set_{key}" for key in update_values)
        return f"UPDATE {self._table} SET {assignments} WHERE {_where(filters, 'where_')}"

    def build_delete(self, filters: dict) -> str:
        self.values = filters
        return f"DELETE FROM {self._table} WHERE {_where(filters)}"

    def get_execute_values(self) -> dict:
        return self.values
