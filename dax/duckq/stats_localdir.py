import os
import glob
import logging
import csv
import yaml

import pandas as pd


logger = logging.getLogger('dax')


def load_stats_localdir(rootdir, projects):
    records = []
    stats = None
    if not projects:
        projects = [x for x in os.listdir(f'{rootdir}/projects') if not x.startswith('.')]

    for p in projects:
        logger.info(f'loading stats:project={p}')
        resources = glob.glob(f'{rootdir}/projects/{p}/ASSESSORS/*/*/STATS')
        logger.info(f'found {len(resources)} STATS folders for project {p}')
        for res in resources:
            logger.debug(f'loading resource:{res}')
            assr = res.rsplit('/', 2)[1]
            _, subj, sess, proctype, _ = assr.split('-x-', 4)
            rec = {
                'ASSR': assr,
                'PROJECT': p,
                'SUBJECT': subj,
                'SESSION': sess,
                'SESSTYPE': 'TBD',
                'SITE': 'TBD',
                'DATE': '',
                'PROCTYPE': proctype,
                'resource': res
            }
            rec.update(_load_resource(res))
            records.append(rec)

    if len(records) > 0:
        stats = pd.DataFrame(records)
    else:
        stats = pd.DataFrame(columns=[
            'ASSR', 'PROJECT', 'SUBJECT', 'SESSION', 'SESSTYPE', 'SITE', 'DATE', 'PROCTYPE'
        ])

    print('load project-level stats')
    pstats = _load_projectlevel_stats(rootdir, projects)
    print(pstats)

    print('append project-level stats')
    stats = pd.concat([stats, pstats])
    print(stats)

    return stats


def _load_dunedinpacni(filename):
    df = pd.read_csv(filename)

    df['SESSION'] = df['ID'].str.split('-x-').str[2]
    df['ASSR'] = df['SESSION'] + '-x-DunedinPACNI'
    df['PROJECT'] = df['ID'].str.split('-x-').str[0]
    df['SUBJECT'] = df['ID'].str.split('-x-').str[1]
    df['PROCTYPE'] = 'DunedinPACNI'
    df['SESSTYPE'] = 'TBD'
    df['SITE'] = 'TBD'
    df['DATE'] = ''

    df = df.drop(columns=['ID'])

    return df


def _load_projectlevel_stats(rootdir, projects):
    stats = pd.DataFrame()
    data = {}

    # Load project-level stats
    for p in os.listdir(f'{rootdir}/projects'):
        pfile = f'{rootdir}/projects/{p}/DAX/stats.yaml'
        if not os.path.exists(pfile):
            logger.debug(f'no project-level stats found:{p}')
            continue

        logger.debug(f'loading project-level stats:{pfile}')
        with open(pfile, 'r', encoding='utf-8') as f:
            data = yaml.safe_load(f)

        # Load dunedinpacni, merge in
        if 'DunedinPACNI' in data:
            filename = f'{rootdir}/{data["DunedinPACNI"]}'
            print(f'loading:{filename}')
            df = _load_dunedinpacni(filename)
            stats = pd.concat([stats, df])

    return stats


def _load_resource(resource):
    data = {}
    files = [x for x in os.listdir(resource) if x.endswith('.txt') or x.endswith('.csv')]

    '''Load key/value pairs from file'''
    if 'stats.csv' in files:
        logger.debug(f'loading file:{resource}/stats.csv')
        data.update(_load_stats_file(f'{resource}/stats.csv'))
    elif 'stats.txt' in files:
        logger.debug(f'loading file:{resource}/stats.txt')
        data.update(_load_stats_file(f'{resource}/stats.txt'))
    else:
        for f in files:
            logger.debug(f'loading file:{resource}/{f}')
            data.update(_load_stats_file(f'{resource}/{f}'))

    return data


def _load_stats_file(filename):

    # Read file to determine format
    lines = []
    with open(filename) as f:
        lines = f.readlines()

    # Redirect by file formatting
    if ('=' in lines[0]) or (len(lines) >= 3 and len(lines[0].split(',')) <= 3):
        return _load_stats_tall(filename)
    else:
        return _load_stats_wide(filename)


def _load_stats_wide(filename):
    data = {}

    with open(filename, newline='') as f:
        # Connect csv reader
        reader = csv.reader(f)

        # Load header from first line
        header = next(reader)

        # Read data from subsequent lines
        for line in reader:
            for i, v in enumerate(line):
                data[header[i]] = v

    return data


def _load_stats_tall(filename):
    data = {}
    rows = []

    try:
        with open(filename) as f:
            rows = f.readlines()

        if len(rows) == 1 and rows[0].startswith('excess_spikes') and 'spike_count' in rows[0]:
            _tmp = rows[0]
            rows[0] = _tmp.split('spike_count')[0]
            rows.append('spike_count' + _tmp.split('spike_count')[1])

        for r in rows:
            (k, v) = r.strip().replace('=', ',').split(',')
            data[k] = v
    except ValueError as err:
        logger.error(f'cannot load stats file:{filename}:{err}')
        return {}

    return data
