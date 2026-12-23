"""Additive workspace migration and role-scoped business workflows."""
import json
import os
import urllib.request
from datetime import date
from typing import Literal

from fastapi import HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field

MIGRATION = """
BEGIN IMMEDIATE;
CREATE TABLE IF NOT EXISTS records(
 id INTEGER PRIMARY KEY, kind TEXT NOT NULL, dept TEXT NOT NULL,
 owner INTEGER NOT NULL REFERENCES users, title TEXT NOT NULL, body TEXT NOT NULL,
 day TEXT, cents INTEGER NOT NULL, client INTEGER REFERENCES records,
 stage TEXT NOT NULL, reviewer INTEGER REFERENCES users, created TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS records_scope ON records(dept,kind);
CREATE TABLE IF NOT EXISTS dependencies(
 task INTEGER REFERENCES tasks, prerequisite INTEGER REFERENCES tasks,
 PRIMARY KEY(task,prerequisite));
CREATE TABLE IF NOT EXISTS capacity(person INTEGER PRIMARY KEY REFERENCES users, slots INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS seen(person INTEGER REFERENCES users, notice TEXT, PRIMARY KEY(person,notice));
CREATE TABLE IF NOT EXISTS usage_daily(day TEXT PRIMARY KEY, calls INTEGER NOT NULL);
PRAGMA user_version=1;
COMMIT;
"""
