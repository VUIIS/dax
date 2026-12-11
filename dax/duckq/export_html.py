import os

import pandas as pd

from dax.exports.export_html import save as save_html
from dax.duckq.taskqueue import TaskQueue
from dax.duckq.projectinfo import load_localdir
from dax.duckq.stats_localdir import load_stats_localdir


def _load_projects(rootdir, projects):
    records = []
    stats = None
    data = {'scans': [], 'assessors': [], 'subjects': [], 'sessions': []}

    if projects:
        _projects = projects
    else:
        _projects = [x for x in os.listdir(f'{rootdir}/projects') if not x.startswith('.')]

    for p in _projects:
        print(f'loading project for html:{p}')
        pdata = load_localdir(rootdir, p)
        for k in data.keys():
            print(f'appending data for html:{p}:{k}')
            data[k].extend(pdata[k])

    return data


def save(rootdir, filename, dbfile=None, projects=None, tabs=False, emojis=False):

    if projects:
        projects = projects.replace(' ','').split(',') or None

    if not dbfile:
        dbfile = f'{rootdir}/db/dax.duckdb'

    # Load data
    info = _load_projects(rootdir, projects)

    # Convert to df
    data = {}
    for k in info.keys():
        data[k] = pd.DataFrame(info[k])

    if 'stats' in tabs:
        print('loading stats')
        # TODO: merge assessor columns into stats SESSTYPE, SITE from data['assessors']
        df = load_stats_localdir(rootdir, projects)
        df['SESSTYPE'] = 'TBD'
        df['SITE'] = 'TBD'
        df['DATE'] = ''
        data['stats'] = df

    # Save html file
    print(f'saving file:{filename}:{projects=}')
    save_html(data, filename, projects=projects, tabs=tabs, emojis=emojis)
