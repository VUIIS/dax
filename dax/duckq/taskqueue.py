""" Stores database in .duckdb file. All SQL should be in this file"""
import logging

import duckdb


logger = logging.getLogger('dax')


class TaskQueue(object):
    def __init__(self, filename):
        self._filename = filename
        self._initdb()

    def _initdb(self):
        filename = self._filename

        with duckdb.connect(filename) as con:
            table_names = (con.sql('SHOW ALL TABLES').df())['name'].tolist()

        if 'taskqueue' not in table_names:
           self._add_taskqueue()

        if 'analyses' not in table_names:
           self._add_analyses()

    def load_data(self):
        data = {}
        filename = self._filename

        '''Load all tables from duckdb file as dict of df'''
        with duckdb.connect(filename) as con:
            table_names = (con.sql('SHOW ALL TABLES').df())['name'].tolist()
            for t in table_names:
                data[t] = con.sql(f"SELECT * FROM {t}").df()
                data[t] = data[t].fillna('')
        
        return data

    def load_taskqueue(self):
        filename = self._filename

        with duckdb.connect(filename) as con:
            df = con.sql(f"SELECT * FROM taskqueue").df()
            df.fillna('')
        
        return df

    def load_analyses(self):
        filename = self._filename

        with duckdb.connect(filename) as con:
            df = con.sql(f"SELECT * FROM analyses").df()
            df.fillna('')
        
        return df

    def clear_taskqueue(self):
        filename = self._filename

        with duckdb.connect(filename) as con:
            con.sql("DELETE FROM taskqueue")

    def _delete_taskqueue(self):
        filename = self._filename

        with duckdb.connect(filename) as con:
            con.sql("DROP TABLE IF EXISTS taskqueue")

    def _add_taskqueue(self):
        filename = self._filename

        with duckdb.connect(filename) as con:
            con.execute("""
                CREATE TABLE taskqueue (
                    ASSR VARCHAR PRIMARY KEY,
                    PROCTYPE VARCHAR,
                    INPUTS VARCHAR,
                    PROJECT VARCHAR,
                    SUBJECT VARCHAR,
                    SESSION VARCHAR,
                    PROCSTATUS VARCHAR,
                    PROCVERSION VARCHAR,
                    TIMEREQ VARCHAR,
                    MEMREQ VARCHAR,
                    YAMLFILE VARCHAR,
                    USERINPUTS VARCHAR,
                    INPUTLIST VARCHAR,
                    VAR2VAL VARCHAR,
                    JOBID VARCHAR,
                    JOBNODE VARCHAR,
                    JOBDATE VARCHAR,
                    JOBSTARTTIME VARCHAR,
                    JOBENDTIME VARCHAR,
                    TIMEUSED VARCHAR,
                    MEMUSED VARCHAR
                    )
                """
            )

    def _add_analyses(self):
        filename = self._filename

        with duckdb.connect(filename) as con:
            con.execute("""
                CREATE TABLE analyses (
                    ID VARCHAR PRIMARY KEY,
                    SUBJECTS VARCHAR,
                    JOBID VARCHAR,
                    JOBNODE VARCHAR,
                    JOBSTARTTIME VARCHAR,
                    JOBENDTIME VARCHAR,
                    STATUS VARCHAR,
                    TIMEREQ VARCHAR,
                    MEMREQ VARCHAR,
                    TIMEUSED VARCHAR,
                    MEMUSED VARCHAR,
                    OUTPUT VARCHAR
                    )
                """
            )

    def delete_task(self, assr):
        filename = self._filename

        with duckdb.connect(filename) as con:
            con.sql(f"DELETE FROM taskqueue WHERE ASSR = '{assr}'")

    def delete_deleteme(self, assr):
        filename = self._filename

        with duckdb.connect(filename) as con:
            con.sql("DELETE FROM taskqueue WHERE PROCSTATUS = 'DELETEME'")


    def set_task(self, task):
        filename = self._filename
        logger.debug(f'setting task in duckdb:{task}:{filename}')

        with duckdb.connect(filename) as con:
            con.execute("""
                INSERT OR REPLACE INTO taskqueue (
                    ASSR,
                    PROCTYPE,
                    INPUTS,
                    PROJECT,
                    SUBJECT,
                    SESSION,
                    PROCSTATUS,
                    PROCVERSION,
                    INPUTLIST,
                    VAR2VAL,
                    TIMEREQ,
                    MEMREQ,
                    YAMLFILE,
                    USERINPUTS
                )
                VALUES
                (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    task['ASSR'],
                    task['PROCTYPE'],
                    task['INPUTS'],
                    task['PROJECT'],
                    task['SUBJECT'],
                    task['SESSION'],
                    task['PROCSTATUS'],
                    task['PROCVERSION'],
                    task['INPUTLIST'],
                    task['VAR2VAL'],
                    task['TIMEREQ'],
                    task['MEMREQ'],
                    task['YAMLFILE'],
                    task['USERINPUTS']
                ]
            )

        logger.debug(f'task set in duckdb:{task}:{filename}')

    def set_analysis(self, analysis):
        filename = self._filename
        logger.debug(f'setting analysis in duckdb:{analysis}:{filename}')

        with duckdb.connect(filename) as con:
            con.execute("""
                INSERT OR REPLACE INTO analyses (
                    ID,
                    SUBJECTS,
                    JOBID,
                    JOBNODE,
                    JOBSTARTTIME,
                    JOBENDTIME,
                    STATUS,
                    TIMEREQ,
                    MEMREQ,
                    TIMEUSED,
                    MEMUSED,
                    OUTPUT
                )
                VALUES
                (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    analysis['ID'],
                    analysis['SUBJECTS'],
                    analysis['JOBID'],
                    analysis['JOBNODE'],
                    analysis['JOBSTARTTIME'],
                    analysis['JOBENDTIME'],
                    analysis['STATUS'],
                    analysis['TIMEREQ'],
                    analysis['MEMREQ'],
                    analysis['TIMEUSED'],
                    analysis['MEMUSED'],
                    analysis['OUTPUT']
                ]
            )

        logger.debug(f'analysis set in duckdb:{analysis}:{filename}')

    def update_tasks(self, updates):
        filename = self._filename
        key = 'ASSR'
        table = 'taskqueue'

        # Get all columns not key
        columns = list(dict.fromkeys(col for record in updates for col in record if col != key))
        if not columns:
            logger.debug('empty updates')
            return

        # Make (columns,present)
        value_columns = [item for c in columns for item in (c, f"{c}_present")]

        # Build values ? string
        values_query = ", ".join(
            "(" + ", ".join("?" for _ in range(1 + 2*len(columns))) + ")"
            for _ in updates
        )

        # Generate string of columns to update
        set_query = ", ".join(
            f"{c} = CASE WHEN v.{c}_present THEN v.{c} "
            f"ELSE a.{c} END"
            for c in columns
        )

        # Build full query
        full_query = f"""
            UPDATE {table} AS a
            SET {set_query}
            FROM (VALUES {values_query}) AS v 
                ({key}, {", ".join(value_columns)})
            WHERE a.{key} = v.{key}
        """

        # Get data rows to update
        data = []
        for u in updates:
            data.append(u[key])
            for c in columns:
                data.extend([u.get(c), c in u])

        # Apply batch of updates
        with duckdb.connect(filename) as con:
            con.execute(full_query, data)

    def update_analyses(self, updates):
        filename = self._filename
        key = 'ID'
        table = 'analyses'

        # Get all columns not key
        columns = list(dict.fromkeys(col for record in updates for col in record if col != key))
        if not columns:
            logger.debug('empty updates')
            return

        # Make (columns,present)
        value_columns = [item for c in columns for item in (c, f"{c}_present")]

        # Build values ? string
        values_query = ", ".join(
            "(" + ", ".join("?" for _ in range(1 + 2*len(columns))) + ")"
            for _ in updates
        )

        # Generate string of columns to update
        set_query = ", ".join(
            f"{c} = CASE WHEN v.{c}_present THEN v.{c} "
            f"ELSE a.{c} END"
            for c in columns
        )

        # Build full query
        full_query = f"""
            UPDATE {table} AS a
            SET {set_query}
            FROM (VALUES {values_query}) AS v 
                ({key}, {", ".join(value_columns)})
            WHERE a.{key} = v.{key}
        """

        # Get data rows to update
        data = []
        for u in updates:
            data.append(u[key])
            for c in columns:
                data.extend([u.get(c), c in u])

        # Apply batch of updates
        with duckdb.connect(filename) as con:
            con.execute(full_query, data)
