"""NOVA workforce. Rules own dispatch and actions. Models have no write tools."""
import calendar
import json
import os
import secrets
import urllib.request
from datetime import datetime, timedelta
from typing import Literal

from fastapi import Request
from pydantic import Field
from suite import Payload, check

TEAMS = {'Leadership':'NOVA', 'Technology':'ATLAS', 'Marketing & BD':'PULSE',
         'Commercial':'NEXUS', 'Operations':'ORBIT'}
ROLES = {
    'ATLAS':'Engineering delivery and technical dependencies',
    'PULSE':'Campaign delivery and lead follow-ups',
    'NEXUS':'Client pipeline and quotation decisions',
    'ORBIT':'Operations, capacity and coordination',
    'LEDGER':'Cash movements and net position',
    'AURA':'Check-ins and internal support requests',
    'ARCHIVE':'Department knowledge coverage',
    'NOVA':'Executive priorities and company risk',
}
TIMES = '08:30,09:00,10:00,12:00,14:00,16:00,17:30,18:00,18:30'
MIGRATION = """
BEGIN IMMEDIATE;
CREATE TABLE IF NOT EXISTS agent_config(
 name TEXT PRIMARY KEY, level INTEGER NOT NULL, times TEXT NOT NULL, focus TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS agent_policy(
 id INTEGER PRIMARY KEY CHECK(id=1), paused INTEGER NOT NULL, daily_limit INTEGER NOT NULL);
INSERT OR IGNORE INTO agent_policy VALUES(1,0,30);
CREATE TABLE IF NOT EXISTS agent_advice(
 run INTEGER PRIMARY KEY REFERENCES agent_runs, provider TEXT NOT NULL, body TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS agent_runs(
 id INTEGER PRIMARY KEY, agent TEXT NOT NULL, slot TEXT NOT NULL, created TEXT NOT NULL,
 summary TEXT NOT NULL, facts TEXT NOT NULL, UNIQUE(agent,slot));
CREATE TABLE IF NOT EXISTS agent_jobs(
 id INTEGER PRIMARY KEY, origin TEXT NOT NULL, destination TEXT NOT NULL,
 task INTEGER REFERENCES tasks, prerequisite INTEGER REFERENCES tasks,
 sender INTEGER REFERENCES users, message TEXT NOT NULL, state TEXT NOT NULL,
 created TEXT NOT NULL, updated TEXT NOT NULL, dedup TEXT UNIQUE);
CREATE TABLE IF NOT EXISTS agent_notes(
 id INTEGER PRIMARY KEY, owner INTEGER NOT NULL REFERENCES users, agent TEXT NOT NULL,
 kind TEXT NOT NULL, body TEXT NOT NULL, created TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS notes_owner ON agent_notes(owner,agent,id);
CREATE TABLE IF NOT EXISTS agent_mail(
 id INTEGER PRIMARY KEY, recipient INTEGER REFERENCES users, agent TEXT NOT NULL,
 day TEXT NOT NULL, message TEXT NOT NULL, dedup TEXT UNIQUE);
CREATE INDEX IF NOT EXISTS mail_user ON agent_mail(recipient,day);
PRAGMA user_version=2;
COMMIT;
"""

def migrate(c):
    if c.execute('PRAGMA user_version').fetchone()[0] == 1:
        c.executescript(MIGRATION)
    c.executemany('INSERT OR IGNORE INTO agent_config VALUES(?,3,?,?)',
                  [(name,TIMES,focus) for name,focus in ROLES.items()])

def policy(c):
    return dict(c.execute('SELECT * FROM agent_policy').fetchone())

def registry(c):
    return {r['name']:dict(r) for r in c.execute('SELECT * FROM agent_config')}

def permitted(u):
    if u['role']=='admin':
        return list(ROLES)
    return [TEAMS[u['dept']], 'AURA','ARCHIVE']
