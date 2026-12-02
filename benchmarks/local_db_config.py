"""Configuracion MySQL coherente para los ejecutores locales."""

import os

from sqlalchemy.engine import URL, make_url


def local_database_url():
    if os.getenv("DB_TYPE", "mysql") != "mysql":
        raise ValueError("El protocolo local requiere DB_TYPE=mysql.")
    expected = URL.create(
        "mysql+pymysql",
        username=os.getenv("DB_USER", "root"),
        password=os.getenv("DB_PASS", ""),
        host=os.getenv("DB_HOST", "127.0.0.1"),
        port=int(os.getenv("DB_PORT", "3306")),
        database=os.getenv("DB_NAME", "bench_apy"),
    )
    supplied = os.getenv("DB_URL")
    if supplied and make_url(supplied) != expected:
        raise ValueError("DB_URL no coincide con DB_TYPE, DB_HOST, DB_PORT, DB_NAME, DB_USER y DB_PASS.")
    return expected


if __name__ == "__main__":
    print(local_database_url().render_as_string(hide_password=False))
