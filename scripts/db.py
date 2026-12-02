#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""数据层：SQLite 数据库（增 / 删 / 改 / 查 / 导入 / 导出 / 审计）

设计原则
  1. 数据库是唯一事实来源（single source of truth）。CSV / Excel 只是导入导出的交换格式。
  2. 主键 (task, tool)：同一个任务同一个工具只有一行，重复导入即更新（upsert）。
  3. 删除是软删除（deleted=1），行仍在库里，审计可追；界面默认不显示已删行。
  4. 所有写操作落 audit_log，谁在什么时候改了什么都能查。
  5. 飞轮记录单独一张表，和训练用的 measurements 分开，避免污染。
"""
import json
import os
import sqlite3
from datetime import datetime, timezone

import pandas as pd

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(BASE, 'data')
DB_PATH = os.path.join(DATA_DIR, 'dlf.db')

METRIC_COLS = ['A1_ARI_batch', 'A2_ASW_batch', 'A3_iLISI', 'A4_NMI_batch',
               'A6_PCR_batch', 'A7_graph_conn', 'B1_ARI_celltype', 'B2_ASW_celltype',
               'B3_cLISI', 'B4_NMI_celltype', 'C1_N2N_fidelity']
META_COLS = ['mya', 'dim']
FEATURE_COLS = METRIC_COLS + META_COLS + ['y_bal']

SCHEMA = """
CREATE TABLE IF NOT EXISTS tasks (
  task       TEXT PRIMARY KEY,
  species1   TEXT,
  species2   TEXT,
  mya        REAL,
  organ      TEXT,
  note       TEXT,
  created_at TEXT
);

CREATE TABLE IF NOT EXISTS measurements (
  id              INTEGER PRIMARY KEY AUTOINCREMENT,
  task            TEXT NOT NULL,
  tool            TEXT NOT NULL,
  y_bal           REAL,
  A1_ARI_batch    REAL, A2_ASW_batch    REAL, A3_iLISI        REAL,
  A4_NMI_batch    REAL, A6_PCR_batch    REAL, A7_graph_conn   REAL,
  B1_ARI_celltype REAL, B2_ASW_celltype REAL, B3_cLISI        REAL,
  B4_NMI_celltype REAL, C1_N2N_fidelity REAL,
  mya             REAL,
  dim             INTEGER,
  y_source        TEXT    DEFAULT 'label_transfer',
  embed_source    TEXT,
  cells           INTEGER,
  record_id       TEXT,
  qc_status       TEXT    DEFAULT 'pass',
  source          TEXT,
  deleted         INTEGER DEFAULT 0,
  created_at      TEXT,
  updated_at      TEXT,
  UNIQUE(task, tool)
);

CREATE TABLE IF NOT EXISTS flywheel_records (
  record_id    TEXT PRIMARY KEY,
  created_at   TEXT,
  task         TEXT,
  tool         TEXT,
  payload      TEXT,
  qc_status    TEXT,
  qc_reasons   TEXT,
  used_in_training INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS model_versions (
  version        TEXT PRIMARY KEY,
  created_at     TEXT,
  n_samples      INTEGER,
  n_tasks        INTEGER,
  loto_r2        REAL,
  loto_mae       REAL,
  top1           TEXT,
  groupkfold_r2  REAL,
  ext_rho        REAL,
  ext_top1       TEXT,
  model_file     TEXT,
  snapshot       TEXT,
  notes          TEXT,
  is_current     INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS audit_log (
  id     INTEGER PRIMARY KEY AUTOINCREMENT,
  at     TEXT,
  action TEXT,
  target TEXT,
  detail TEXT
);

CREATE INDEX IF NOT EXISTS idx_meas_task ON measurements(task);
CREATE INDEX IF NOT EXISTS idx_meas_deleted ON measurements(deleted);
CREATE INDEX IF NOT EXISTS idx_fw_task ON flywheel_records(task);
"""


def _now():
    return datetime.now(timezone.utc).astimezone().isoformat(timespec='seconds')


def connect():
    os.makedirs(DATA_DIR, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=15)
    conn.row_factory = sqlite3.Row
    conn.execute('PRAGMA journal_mode=WAL')
    conn.execute('PRAGMA foreign_keys=ON')
    return conn


def init_db():
    conn = connect()
    try:
        conn.executescript(SCHEMA)
        conn.commit()
    finally:
        conn.close()


def audit(action, target='', detail='', conn=None):
    own = conn is None
    conn = conn or connect()
    try:
        conn.execute('INSERT INTO audit_log(at,action,target,detail) VALUES(?,?,?,?)',
                     (_now(), action, str(target), str(detail)[:2000]))
        if own:
            conn.commit()
    finally:
        if own:
            conn.close()


# ---------------------------- 任务 ----------------------------
def upsert_task(task, species1=None, species2=None, mya=None, organ=None, note=None):
    conn = connect()
    try:
        conn.execute("""
            INSERT INTO tasks(task,species1,species2,mya,organ,note,created_at)
            VALUES(?,?,?,?,?,?,?)
            ON CONFLICT(task) DO UPDATE SET
              species1=COALESCE(excluded.species1,tasks.species1),
              species2=COALESCE(excluded.species2,tasks.species2),
              mya=COALESCE(excluded.mya,tasks.mya),
              organ=COALESCE(excluded.organ,tasks.organ),
              note=COALESCE(excluded.note,tasks.note)
        """, (task, species1, species2, mya, organ, note, _now()))
        conn.commit()
    finally:
        conn.close()


def list_tasks():
    conn = connect()
    try:
        rows = conn.execute('SELECT * FROM tasks ORDER BY task').fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


# ---------------------------- 测量数据 ----------------------------
def upsert_measurement(task, tool, values, source='manual', conn=None):
    """按 (task, tool) 写入或更新一行。values 是 dict，含特征列。"""
    own = conn is None
    conn = conn or connect()
    cols = ['task', 'tool'] + [c for c in METRIC_COLS + META_COLS +
                               ['y_bal', 'y_source', 'embed_source', 'cells',
                                'record_id', 'qc_status', 'source']]
    vals = [task, tool] + [values.get(c) for c in
                           METRIC_COLS + META_COLS +
                           ['y_bal', 'y_source', 'embed_source', 'cells',
                            'record_id', 'qc_status', 'source']]
    vals[cols.index('source')] = values.get('source', source)
    vals[cols.index('y_source')] = values.get('y_source', 'label_transfer')
    vals[cols.index('qc_status')] = values.get('qc_status', 'pass')
    try:
        exist = conn.execute('SELECT id FROM measurements WHERE task=? AND tool=?',
                             (task, tool)).fetchone()
        now = _now()
        if exist:
            sets = ', '.join('%s=?' % c for c in cols[2:])
            conn.execute('UPDATE measurements SET %s, deleted=0, updated_at=? WHERE id=?' % sets,
                         vals[2:] + [now, exist['id']])
            action = 'update'
            rid = exist['id']
        else:
            ph = ', '.join('?' * (len(cols) + 2))
            conn.execute('INSERT INTO measurements(%s,created_at,updated_at) VALUES(%s)'
                         % (', '.join(cols), ph), vals + [now, now])
            action = 'insert'
            rid = conn.execute('SELECT last_insert_rowid() AS i').fetchone()['i']
        if own:
            conn.commit()
        return action, rid
    finally:
        if own:
            conn.close()


def bulk_upsert(df, source='csv_import'):
    """批量写入，返回 {insert, update, skipped}。缺 task/tool 的行跳过。"""
    stats = {'insert': 0, 'update': 0, 'skipped': 0}
    conn = connect()
    try:
        for _, r in df.iterrows():
            task, tool = r.get('task'), r.get('tool')
            if not task or not tool:
                stats['skipped'] += 1
                continue
            values = {c: (None if pd.isna(r.get(c)) else r.get(c))
                      for c in METRIC_COLS + META_COLS +
                      ['y_bal', 'y_source', 'embed_source', 'cells', 'record_id', 'qc_status']}
            values['source'] = source
            act, _ = upsert_measurement(str(task).strip().upper(), str(tool).strip(),
                                        values, source=source, conn=conn)
            stats[act] += 1
        conn.commit()
    finally:
        conn.close()
    audit('bulk_upsert', source, json.dumps(stats, ensure_ascii=False))
    return stats


def get_measurements_df(include_deleted=False, task=None, only_complete=False):
    conn = connect()
    try:
        q = 'SELECT * FROM measurements WHERE 1=1'
        args = []
        if not include_deleted:
            q += ' AND deleted=0'
        if task:
            q += ' AND task=?'
            args.append(task)
        q += ' ORDER BY task, tool'
        df = pd.read_sql_query(q, conn, params=args)
    finally:
        conn.close()
    if only_complete and len(df):
        df = df.dropna(subset=FEATURE_COLS)
    return df


def delete_measurement(task, tool, hard=False):
    """软删除（默认）：保留行供审计，界面不再显示。"""
    conn = connect()
    try:
        if hard:
            conn.execute('DELETE FROM measurements WHERE task=? AND tool=?', (task, tool))
            act = 'hard_delete'
        else:
            conn.execute('UPDATE measurements SET deleted=1, updated_at=? WHERE task=? AND tool=?',
                         (_now(), task, tool))
            act = 'soft_delete'
        conn.commit()
        audit(act, '%s/%s' % (task, tool))
        return act
    finally:
        conn.close()


def restore_measurement(task, tool):
    conn = connect()
    try:
        conn.execute('UPDATE measurements SET deleted=0, updated_at=? WHERE task=? AND tool=?',
                     (_now(), task, tool))
        conn.commit()
        audit('restore', '%s/%s' % (task, tool))
    finally:
        conn.close()


def count_summary():
    conn = connect()
    try:
        total = conn.execute('SELECT COUNT(*) c FROM measurements WHERE deleted=0').fetchone()['c']
        tasks = conn.execute('SELECT COUNT(DISTINCT task) c FROM measurements WHERE deleted=0').fetchone()['c']
        deleted = conn.execute('SELECT COUNT(*) c FROM measurements WHERE deleted=1').fetchone()['c']
        fw = conn.execute('SELECT COUNT(*) c FROM flywheel_records').fetchone()['c']
        return {'measurements': total, 'tasks': tasks, 'deleted': deleted, 'flywheel': fw}
    finally:
        conn.close()


# ---------------------------- 导入 / 导出 ----------------------------
REQUIRED_FOR_IMPORT = ['task', 'tool', 'y_bal', 'mya', 'dim'] + METRIC_COLS


def preview_import(file_bytes, filename):
    """读入并校验，返回 (df, 报告)。不写库。"""
    import io
    name = (filename or '').lower()
    if name.endswith(('.xlsx', '.xls')):
        df = pd.read_excel(io.BytesIO(file_bytes))
    else:
        df = pd.read_csv(io.BytesIO(file_bytes))

    df.columns = [str(c).strip() for c in df.columns]
    missing = [c for c in REQUIRED_FOR_IMPORT if c not in df.columns]
    report = {'rows': len(df), 'missing_columns': missing,
              'unknown_columns': [c for c in df.columns if c not in REQUIRED_FOR_IMPORT
                                  and c not in ('species1', 'species2', 'organ', 'note',
                                                'embed_source', 'cells', 'qc_status',
                                                'y_source', 'record_id')]}
    if missing:
        return df, report
    # 数值列强制转数字，非数字变 NaN
    for c in METRIC_COLS + META_COLS + ['y_bal']:
        df[c] = pd.to_numeric(df[c], errors='coerce')
    report['incomplete_rows'] = int(df[FEATURE_COLS].isna().any(axis=1).sum())
    report['duplicate_keys'] = int(df.duplicated(subset=['task', 'tool']).sum())
    return df, report


def export_excel_bytes(df=None, extra_sheets=None):
    """导出 Excel（多 sheet：数据 / 任务 / 模型版本 / 审计）。"""
    import io
    df = get_measurements_df() if df is None else df
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine='openpyxl') as w:
        df.drop(columns=[c for c in ['id', 'deleted'] if c in df.columns]) \
          .to_excel(w, sheet_name='measurements', index=False)
        pd.DataFrame(list_tasks()).to_excel(w, sheet_name='tasks', index=False)
        pd.DataFrame(list_model_versions()).to_excel(w, sheet_name='model_versions', index=False)
        pd.read_sql_query('SELECT * FROM audit_log ORDER BY id DESC LIMIT 500', connect()) \
          .to_excel(w, sheet_name='audit_log', index=False)
        for name, d in (extra_sheets or {}).items():
            d.to_excel(w, sheet_name=name[:28], index=False)
    return buf.getvalue()


def export_csv_bytes(df=None):
    df = get_measurements_df() if df is None else df
    return df.drop(columns=[c for c in ['id', 'deleted'] if c in df.columns]) \
             .to_csv(index=False).encode('utf-8-sig')


def template_bytes():
    """给用户的导入模板（表头 + 一行示例）。"""
    row = {c: '' for c in ['task', 'tool', 'y_bal', 'mya', 'dim'] + METRIC_COLS}
    row.update({'task': 'T12', 'tool': 'Harmony', 'y_bal': 0.76, 'mya': 435.1, 'dim': 30})
    return pd.DataFrame([row]).to_csv(index=False).encode('utf-8-sig')


# ---------------------------- 飞轮 ----------------------------
def add_flywheel_record(record):
    conn = connect()
    try:
        o = record.get('output', {}) or {}
        conn.execute("""
          INSERT INTO flywheel_records(record_id,created_at,task,tool,payload,qc_status,qc_reasons)
          VALUES(?,?,?,?,?,?,?)
          ON CONFLICT(record_id) DO UPDATE SET
            qc_status=excluded.qc_status, qc_reasons=excluded.qc_reasons
        """, (record.get('record_id'), record.get('created_at') or _now(),
              o.get('task'), o.get('tool'),
              json.dumps(record, ensure_ascii=False),
              (record.get('qc') or {}).get('status', 'pending'),
              json.dumps((record.get('qc') or {}).get('reasons', []), ensure_ascii=False)))
        conn.commit()
        audit('flywheel_add', record.get('record_id'))
    finally:
        conn.close()


def list_flywheel_records(qc_status=None):
    conn = connect()
    try:
        q = 'SELECT * FROM flywheel_records'
        args = []
        if qc_status:
            q += ' WHERE qc_status=?'
            args.append(qc_status)
        q += ' ORDER BY created_at DESC'
        return pd.read_sql_query(q, conn, params=args)
    finally:
        conn.close()


def mark_flywheel_used(record_ids):
    if not record_ids:
        return
    conn = connect()
    try:
        conn.executemany('UPDATE flywheel_records SET used_in_training=1 WHERE record_id=?',
                         [(r,) for r in record_ids])
        conn.commit()
    finally:
        conn.close()


# ---------------------------- 模型版本 ----------------------------
def list_model_versions():
    conn = connect()
    try:
        return pd.read_sql_query(
            'SELECT * FROM model_versions ORDER BY created_at DESC', conn)
    finally:
        conn.close()


def add_model_version(version, n_samples, n_tasks, loto_r2, loto_mae, top1,
                      groupkfold_r2=None, ext_rho=None, ext_top1=None,
                      model_file=None, snapshot=None, notes=None, make_current=True):
    conn = connect()
    try:
        conn.execute("""
          INSERT OR REPLACE INTO model_versions
            (version,created_at,n_samples,n_tasks,loto_r2,loto_mae,top1,
             groupkfold_r2,ext_rho,ext_top1,model_file,snapshot,notes,is_current)
          VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        """, (version, _now(), n_samples, n_tasks, loto_r2, loto_mae, top1,
              groupkfold_r2, ext_rho, ext_top1, model_file, snapshot, notes,
              1 if make_current else 0))
        if make_current:
            conn.execute('UPDATE model_versions SET is_current=0 WHERE version<>?', (version,))
        conn.commit()
        audit('model_version_add', version, notes or '')
    finally:
        conn.close()


def current_model_version():
    conn = connect()
    try:
        r = conn.execute('SELECT * FROM model_versions WHERE is_current=1 LIMIT 1').fetchone()
        return dict(r) if r else None
    finally:
        conn.close()


# ---------------------------- 一次性迁移 ----------------------------
def migrate_from_csv(csv_path):
    """把历史 CSV 灌进库（幂等）。返回统计。"""
    df = pd.read_csv(csv_path)
    for c in METRIC_COLS + META_COLS + ['y_bal']:
        if c in df.columns:
            df[c] = pd.to_numeric(df[c], errors='coerce')
    stats = bulk_upsert(df, source='csv_migrate')
    # 任务元信息
    for _, r in df.iterrows():
        if 'mya' in r and not pd.isna(r.get('mya')):
            upsert_task(str(r['task']).upper(), mya=float(r['mya']))
    return stats


if __name__ == '__main__':
    init_db()
    print('DB:', DB_PATH)
    print('summary:', count_summary())
