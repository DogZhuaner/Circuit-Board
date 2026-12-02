import mysql.connector
from mysql.connector import Error

from tools.config import database_config


class MySQLConnector:
    def __init__(self, config=None):
        self.config = database_config() if config is None else config
        self.connection = None
        self.last_error = None

    def connect(self):
        if self.connection is None or not self.connection.is_connected():
            self.connection = mysql.connector.connect(**{**self.config, "autocommit": True})

    def query(self, sql, params=None):
        self.last_error = None
        try:
            self.connect()
            with self.connection.cursor() as cursor:
                cursor.execute(sql, params or ())
                return cursor.fetchall()
        except Error as exc:
            self.last_error = exc
            return []

    def execute(self, sql, params=None):
        self.last_error = None
        try:
            self.connect()
            with self.connection.cursor() as cursor:
                cursor.execute(sql, params or ())
            return True
        except Error as exc:
            self.last_error = exc
            return False

    def close(self):
        if self.connection is not None:
            self.connection.close()
            self.connection = None
