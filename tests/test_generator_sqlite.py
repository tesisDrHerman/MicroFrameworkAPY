import unittest
import sys
import os
import tempfile
from unittest.mock import patch
import sqlalchemy
from sqlalchemy import Table, Column, Integer, String, MetaData, create_engine, select, insert

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "venv", "Lib", "site-packages")))

from sqltypes import sqltypes, mapped_sqltypes
from benchmarks.schema_seed import seed_database
from benchmarks.local_db_config import local_database_url
from generator import Database, Generator, Methods, get_db_folder


class TestGeneratorAndSQLTypes(unittest.TestCase):
    """Pruebas para tipos SQL, mapeos y reflexion con base de datos de prueba."""

    def test_local_benchmark_mysql_configuration_matches_all_servers(self):
        with patch.dict(os.environ, {}, clear=True):
            expected = local_database_url()
            self.assertEqual(expected.drivername, "mysql+pymysql")
            self.assertEqual(expected.database, "bench_apy")
            with patch.dict(os.environ, {"DB_PASS": "p@ss:word"}):
                url = local_database_url()
                with patch.dict(os.environ, {"DB_URL": url.render_as_string(hide_password=False)}):
                    self.assertEqual(local_database_url(), url)
                with patch.dict(os.environ, {"DB_URL": "sqlite:///other.db"}):
                    with self.assertRaises(ValueError):
                        local_database_url()
            with patch.dict(os.environ, {"DB_TYPE": "sqlite"}):
                with self.assertRaises(ValueError):
                    local_database_url()

    def test_mysql_database_encodes_credentials(self):
        with patch("generator.create_engine") as create, patch("generator.ThreadSafeSession"):
            db = Database(host="localhost", port=3306, database="bench_apy",
                          username="user name", password="p@ss: word", db_type="mysql")
            url = sqlalchemy.engine.make_url(create.call_args.args[0])
            self.assertEqual(url.username, "user name")
            self.assertEqual(url.password, "p@ss: word")
            self.assertIsNotNone(db.engine())

    def test_database_sqlite_native_support(self):
        """Verifica que la clase Database soporte SQLite y SQLite en memoria sin echo bloqueante."""
        db = Database(database=":memory:", db_type="sqlite", echo=False, threads=8)
        self.assertIsNotNone(db.engine(), "Fallo al inicializar engine SQLite nativo")
        self.assertEqual(db.threads, 8)
        with db.connection() as conn:
            res = conn.execute(sqlalchemy.text("SELECT 100")).scalar()
            self.assertEqual(res, 100)

    def test_generator_threads_configuration(self):
        """Verifica que Generator configure y permita elegir hilos."""
        gen = Generator(threads=6)
        self.assertEqual(gen.threads, 6)
        gen.set_threads(12)
        self.assertEqual(gen.threads, 12)

    def test_get_db_folder_sanitization(self):
        """Verifica que get_db_folder genere nombres de directorio validos sin caracteres ilegales."""
        engine = create_engine("sqlite:///:memory:")
        folder = get_db_folder(engine)
        self.assertNotIn(":", folder, "El nombre de carpeta contiene dos puntos ilegales en Windows")
        self.assertIn("memory", folder)
        self.assertIn("sqlite", folder)

    def test_sqltypes_completeness(self):
        """Verifica que los tipos SQL estandar esten definidos y mapeados a SQLAlchemy."""
        required_types = ["INTEGER", "VARCHAR", "TEXT", "BOOLEAN", "DATETIME", "FLOAT", "JSON"]
        for t in required_types:
            self.assertIn(t, sqltypes, f"Tipo SQL {t} no esta definido en sqltypes.py")
            self.assertIn(t, mapped_sqltypes, f"Tipo SQL {t} no esta mapeado en mapped_sqltypes")

    def test_mapped_sqltypes_python_types(self):
        """Verifica que los tipos mapeados correspondan a tipos nativos de Python."""
        self.assertEqual(mapped_sqltypes["INTEGER"], int)
        self.assertEqual(mapped_sqltypes["VARCHAR"], str)
        self.assertEqual(mapped_sqltypes["BOOLEAN"], bool)
        self.assertEqual(mapped_sqltypes["FLOAT"], float)

    def test_sqlite_in_memory_crud_reflection(self):
        """
        Prueba la reflexion automatizada y operaciones CRUD basicas
        en una base de datos SQLite en memoria (simulando el motor de reflexion de APY).
        """
        engine = create_engine("sqlite:///:memory:", echo=False)
        metadata = MetaData()

        # Crear tabla de prueba
        usuarios = Table(
            "usuarios",
            metadata,
            Column("id", Integer, primary_key=True, autoincrement=True),
            Column("nombre", String(100), nullable=False),
            Column("email", String(100), nullable=False)
        )
        metadata.create_all(engine)

        with engine.connect() as conn:
            # Insertar registro
            conn.execute(insert(usuarios), [{"nombre": "Herman Ayala", "email": "hayala@uas.edu.mx"}])
            conn.commit()

            # Consultar registro
            result = conn.execute(select(usuarios).where(usuarios.c.id == 1)).fetchone()
            self.assertIsNotNone(result)
            self.assertEqual(result.nombre, "Herman Ayala")
            self.assertEqual(result.email, "hayala@uas.edu.mx")

        # Reflexion de esquema (como lo hace generator.py)
        reflected_meta = MetaData()
        reflected_table = Table("usuarios", reflected_meta, autoload_with=engine)
        self.assertEqual(len(reflected_table.columns), 3)
        self.assertIn("id", reflected_table.columns)
        self.assertIn("nombre", reflected_table.columns)

    def test_generator_crud_lifecycle_returns_id_and_reports_missing_rows(self):
        engine = create_engine("sqlite:///:memory:", echo=False)
        metadata = MetaData()
        orders = Table(
            "orders",
            metadata,
            Column("id", Integer, primary_key=True, autoincrement=True),
            Column("total_amount", sqlalchemy.Float, nullable=False),
            Column("status", String(30), nullable=False),
        )
        metadata.create_all(engine)
        generator = Methods.__new__(Methods)
        method = {"method_return": ["CREATED,201"]}

        created, _ = generator.make_post(method, engine.connect(), orders)(
            {"total_amount": 149.95, "status": "confirmed"}
        )
        self.assertEqual(created["id"], 1)

        get_method = {
            "method_return": ["id,INTEGER", "total_amount,FLOAT", "status,VARCHAR"]
        }
        get_order = lambda: generator.make_get(
            get_method, "id", engine.connect(), orders, []
        )
        order, _ = get_order()(id=created["id"])
        self.assertEqual(order[0]["status"], "confirmed")

        generator.make_put(
            {"method_return": ["UPDATED,200"]}, "id", engine.connect(), orders
        )({"total_amount": 299.95, "status": "shipped"}, id=created["id"])
        generator.make_patch(
            {"method_return": ["PATCHED,200"]}, "id", engine.connect(), orders
        )({"status": "delivered"}, id=created["id"])
        order, _ = get_order()(id=created["id"])
        self.assertEqual(order[0]["total_amount"], 299.95)
        self.assertEqual(order[0]["status"], "delivered")

        generator.make_delete(
            {"method_return": ["DELETED,200"]}, "id", engine.connect(), orders
        )(id=created["id"])
        missing, _ = get_order()(id=created["id"])
        self.assertIsNone(missing)

    def test_reused_crud_queries_use_current_ids_and_foreign_key_values(self):
        database = Database(database=":memory:", db_type="sqlite")
        engine = database.engine()
        metadata = MetaData()
        categories = Table(
            "categories", metadata,
            Column("id", Integer, primary_key=True),
            Column("name", String),
        )
        orders = Table(
            "orders", metadata,
            Column("id", Integer, primary_key=True),
            Column("category_id", Integer),
            Column("status", String),
        )
        metadata.create_all(engine)
        with engine.begin() as connection:
            connection.execute(insert(categories), [
                {"id": 1, "name": "first"}, {"id": 2, "name": "second"},
            ])
            connection.execute(insert(orders), [
                {"id": 1, "category_id": 1, "status": "new"},
                {"id": 2, "category_id": 2, "status": "new"},
            ])

        methods = Methods.__new__(Methods)
        methods._Methods__md = MetaData()
        methods._Methods__engine = engine
        fields = [{"column": "category_id", "fk": "True", "fk_field": "categories.id"}]
        get = methods.make_get(
            {"method_return": ["id,INTEGER", "category_id,INTEGER", "status,VARCHAR"]},
            "id", database.connection(), orders, fields,
        )
        update = methods.make_put(
            {"method_return": ["UPDATED,200"]}, "id", database.connection(), orders,
        )
        self.assertEqual(get(id=1)[0][0]["category_id"]["name"], "first")
        self.assertEqual(get(id=2)[0][0]["category_id"]["name"], "second")
        update({"status": "changed"}, id=2)
        self.assertEqual(get(id=1)[0][0]["status"], "new")
        self.assertEqual(get(id=2)[0][0]["status"], "changed")
        with engine.begin() as connection:
            connection.execute(categories.update().where(categories.c.id == 1).values(name="updated"))
        self.assertEqual(get(id=1)[0][0]["category_id"]["name"], "updated")
        self.assertIsNone(get(id=99)[0])

    def test_update_preserves_column_named_like_internal_bind_parameter(self):
        database = Database(database=":memory:", db_type="sqlite")
        engine = database.engine()
        table = Table(
            "items", MetaData(),
            Column("id", Integer, primary_key=True),
            Column("_apy_id", String),
        )
        table.metadata.create_all(engine)
        with engine.begin() as connection:
            connection.execute(insert(table), [{"id": 1, "_apy_id": "old"}])
        methods = Methods.__new__(Methods)
        for build in (methods.make_put, methods.make_patch):
            update = build({"method_return": ["UPDATED,200"]}, "id", database.connection(), table)
            self.assertEqual(update({"_apy_id": "new"}, id=1)[1], [b"200", b"OK"])
            with engine.connect() as connection:
                self.assertEqual(connection.execute(select(table.c._apy_id)).scalar_one(), "new")

    def test_sqlite_seeded_order_ids_are_not_reused_after_delete(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            db_path = os.path.join(temp_dir, "crud-seed.sqlite").replace("\\", "/")
            db_url = "sqlite:///" + db_path
            seed_database(db_url, n_categories=1, n_users=1, n_orders=1)

            engine = create_engine(db_url)
            orders = Table("orders", MetaData(), autoload_with=engine)
            with engine.begin() as connection:
                connection.execute(sqlalchemy.delete(orders))
                result = connection.execute(
                    sqlalchemy.insert(orders).values(
                        user_id=1,
                        category_id=1,
                        total_amount=149.95,
                        status="confirmed",
                    )
                )

            engine.dispose()
            self.assertGreater(result.inserted_primary_key[0], 1)


if __name__ == "__main__":
    unittest.main()

