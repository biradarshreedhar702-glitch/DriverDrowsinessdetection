"""
Create the MySQL database and users table for the signup/login app.

This script does not require the mysql command-line program to be on PATH.
It uses mysql-connector-python and reads connection values from .env.
"""

from __future__ import annotations

import getpass
import os

import mysql.connector
from dotenv import load_dotenv
from mysql.connector import Error


load_dotenv()


def env_value(name: str, default: str = "") -> str:
    """Read an environment variable with a fallback."""

    return os.getenv(name, default).strip()


def main() -> None:
    """Create database and users table."""

    host = env_value("MYSQL_HOST", "localhost")
    port = int(env_value("MYSQL_PORT", "3306"))
    user = env_value("MYSQL_USER", "root")
    password = env_value("MYSQL_PASSWORD")
    database = env_value("MYSQL_DATABASE", "login_system")

    if not password:
        password = getpass.getpass(f"MySQL password for {user}: ")

    try:
        connection = mysql.connector.connect(
            host=host,
            port=port,
            user=user,
            password=password,
            use_pure=True,
        )
        cursor = connection.cursor()

        cursor.execute(f"CREATE DATABASE IF NOT EXISTS `{database}`")
        cursor.execute(f"USE `{database}`")
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INT AUTO_INCREMENT PRIMARY KEY,
                name VARCHAR(100) NOT NULL,
                email VARCHAR(255) NOT NULL UNIQUE,
                password_hash VARCHAR(255) NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        connection.commit()

        print(f"Database '{database}' is ready.")
        print("Users table is ready.")
    except Error as exc:
        print(f"Database setup failed: {exc}")
        raise SystemExit(1) from exc
    finally:
        if "cursor" in locals():
            cursor.close()
        if "connection" in locals() and connection.is_connected():
            connection.close()


if __name__ == "__main__":
    main()
