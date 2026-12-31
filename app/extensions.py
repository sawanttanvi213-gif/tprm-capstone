"""
Shared extension objects.

Created here (not in __init__.py) so any route module can do
`from app.extensions import mysql` without circular imports.
"""
from flask_mysqldb import MySQL

mysql = MySQL()
