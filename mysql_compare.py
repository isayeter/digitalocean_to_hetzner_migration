#!/usr/bin/env python3
"""
MySQL Table Row Count Comparison Script
Connects to two MySQL servers, counts all rows in all tables, and compares.

Requirements: pip install mysql-connector-python
Usage: python3 mysql_compare.py
"""

import pymysql
from concurrent.futures import ThreadPoolExecutor, as_completed
from collections import defaultdict
import sys

# ============================================================
# CONFIGURATION
# ============================================================
SERVER1 = {
    "host": "DO_SERVER_IP",
    "port": 3306,
    "user": "replicator",
    "password": "pass",
    "name": "DigitalOcean"
}

SERVER2 = {
    "host": "127.0.0.1",
    "port": 3306,
    "user": "root",
    "password": "pass",
    "name": "Hetzner"
}


SKIP_DATABASES = {'information_schema', 'performance_schema', 'mysql', 'sys'}
MAX_THREADS = 16 
# ============================================================

def get_connection(server):
    return pymysql.connect(
        host=server["host"],
        port=server["port"],
        user=server["user"],
        password=server["password"],
        connect_timeout=10
    )

def get_databases(server):
    conn = get_connection(server)
    cursor = conn.cursor()
    cursor.execute("SHOW DATABASES")
    dbs = [row[0] for row in cursor.fetchall() if row[0] not in SKIP_DATABASES]
    cursor.close()
    conn.close()
    return dbs

def get_tables(server, database):
    conn = get_connection(server)
    cursor = conn.cursor()
    cursor.execute(f"SHOW TABLES FROM `{database}`")
    tables = [row[0] for row in cursor.fetchall()]
    cursor.close()
    conn.close()
    return tables

def count_table(server, database, table):
    try:
        conn = get_connection(server)
        cursor = conn.cursor()
        cursor.execute(f"SELECT COUNT(*) FROM `{database}`.`{table}`")
        count = cursor.fetchone()[0]
        cursor.close()
        conn.close()
        return count
    except Exception as e:
        return f"ERROR: {e}"

def scan_server(server):
    """Scan all databases and tables on a server, return {db: {table: count}}"""
    print(f"\n📡 Connecting to {server['name']} ({server['host']})...")

    try:
        databases = get_databases(server)
    except Exception as e:
        print(f"❌ Cannot connect to {server['name']}: {e}")
        sys.exit(1)

    print(f"  Found {len(databases)} databases")

    results = defaultdict(dict)

    # Prepare all tasks
    tasks = []
    for db in databases:
        try:
            tables = get_tables(server, db)
            for table in tables:
                tasks.append((db, table))
        except Exception as e:
            print(f"  ⚠️  Cannot get tables for {db}: {e}")

    print(f"  Total tables to count: {len(tasks)}")

    completed = 0
    with ThreadPoolExecutor(max_workers=MAX_THREADS) as executor:
        future_to_task = {
            executor.submit(count_table, server, db, table): (db, table)
            for db, table in tasks
        }
        for future in as_completed(future_to_task):
            db, table = future_to_task[future]
            count = future.result()
            results[db][table] = count
            completed += 1
            if completed % 100 == 0:
                print(f"  Progress: {completed}/{len(tasks)}")

    print(f"  ✅ Done: {completed}/{len(tasks)} tables counted")
    return dict(results)

def compare(data1, data2, name1, name2):
    """Compare two server results and print differences"""
    all_dbs = sorted(set(list(data1.keys()) + list(data2.keys())))

    print("\n" + "="*80)
    print(f"{'DATABASE':<30} {'TABLE':<50} {name1[:15]:>15} {name2[:15]:>15} {'DIFF':>10}")
    print("="*80)

    total_match = 0
    total_diff = 0
    total_missing1 = 0
    total_missing2 = 0
    diff_tables = []

    for db in all_dbs:
        tables1 = data1.get(db, {})
        tables2 = data2.get(db, {})
        all_tables = sorted(set(list(tables1.keys()) + list(tables2.keys())))

        db_has_diff = False
        db_lines = []

        for table in all_tables:
            c1 = tables1.get(table)
            c2 = tables2.get(table)

            if c1 is None:
                db_lines.append(f"  {'':28} {table:<50} {'MISSING':>15} {str(c2):>15} {'N/A':>10}")
                total_missing1 += 1
                db_has_diff = True
                diff_tables.append((db, table, c1, c2))
            elif c2 is None:
                db_lines.append(f"  {'':28} {table:<50} {str(c1):>15} {'MISSING':>15} {'N/A':>10}")
                total_missing2 += 1
                db_has_diff = True
                diff_tables.append((db, table, c1, c2))
            elif isinstance(c1, str) or isinstance(c2, str):
                db_lines.append(f"  {'':28} {table:<50} {str(c1):>15} {str(c2):>15} {'ERROR':>10}")
                db_has_diff = True
            elif c1 != c2:
                diff = c2 - c1
                diff_str = f"+{diff}" if diff > 0 else str(diff)
                db_lines.append(f"  {'':28} {table:<50} {c1:>15,} {c2:>15,} {diff_str:>10}")
                total_diff += 1
                db_has_diff = True
                diff_tables.append((db, table, c1, c2))
            else:
                total_match += 1

        if db_has_diff:
            print(f"\n📦 {db}")
            for line in db_lines:
                print(line)

    print("\n" + "="*80)
    print(f"✅ Matching tables: {total_match}")
    print(f"⚠️  Different row counts: {total_diff}")
    print(f"❌ Missing in {name1}: {total_missing1}")
    print(f"❌ Missing in {name2}: {total_missing2}")
    print("="*80)

    if diff_tables:
        print(f"\n📋 Summary of differences ({len(diff_tables)} tables):")
        print(f"{'DATABASE.TABLE':<60} {name1[:15]:>15} {name2[:15]:>15}")
        print("-"*90)
        for db, table, c1, c2 in diff_tables:
            c1_str = str(c1) if c1 is not None else "MISSING"
            c2_str = str(c2) if c2 is not None else "MISSING"
            print(f"  {db+'.'+table:<58} {c1_str:>15} {c2_str:>15}")

def main():
    print("🔍 MySQL Table Row Count Comparison Tool")
    print(f"  Server 1: {SERVER1['name']} ({SERVER1['host']})")
    print(f"  Server 2: {SERVER2['name']} ({SERVER2['host']})")
    print(f"  Threads: {MAX_THREADS}")

    # Scan both servers in parallel
    with ThreadPoolExecutor(max_workers=2) as executor:
        f1 = executor.submit(scan_server, SERVER1)
        f2 = executor.submit(scan_server, SERVER2)
        data1 = f1.result()
        data2 = f2.result()

    compare(data1, data2, SERVER1["name"], SERVER2["name"])

if __name__ == "__main__":
    main()