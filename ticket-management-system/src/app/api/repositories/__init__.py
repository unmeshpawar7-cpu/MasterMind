"""Data access: the only modules that contain SQL (SQLAlchemy Core, bound parameters only).

Every function takes the caller's connection, so a service can group several of them in one transaction.
"""
