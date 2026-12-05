"""Veritabanı bağlantısı (MSSQL, pyodbc). Bağlantı metni .env'deki DB_BAGLANTI."""

import pyodbc

from .ayarlar import DB_BAGLANTI


def baglan() -> pyodbc.Connection:
    return pyodbc.connect(DB_BAGLANTI)
