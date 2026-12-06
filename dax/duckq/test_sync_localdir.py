import os, sys

import pandas as pd


import os, sys

import pandas as pd

from dax.duckq.projectinfo import load_localdir
from dax.duckq.taskqueue import TaskQueue


# Compare assessors.tsv to localdir
# Compare assessors in duckdb taskqueue to assessors.tsv
# Delete duplicates in taskqueue (only if not in localdir)
# Import assessors form disk that are missing in assessors.tsv,
# also compare to taskqueue (include "DELETEME")


def run(rootdir, project):
    # Load each source
    t_assessors = _load_tsv(rootdir, project)
    q_assessors = _load_taskqueue(rootdir, project)
    d_assessors = _load_localdir(rootdir, project)

    print(f'tsv:{len(t_assessors)}')
    print(f'queue:{len(q_assessors)}')
    print(f'dir:{len(d_assessors)}')


def _load_tsv(rootdir, project):
    filename = f'{rootdir}/projects/{projects}/DAX/assessors.tsv'

    df = pd.read_csv(filename, sep="\t" ).fillna('')

    return df


def _load_taskqueue(rootdir, project):
    filename = f'{rootdir}/projects/db/dax.duckdb'

    df = TaskQueue(filename).load_taskqueue()

    df = df[df['PROJECT'] == project]

    return df


def _load_localdir(rootdir, project):
    df = None
    data = []

    subjects = os.listdir(f'{rootdir}/projects/{project}/ASSESSORS')
    subjects = [x for x in subjects if not x.startswith('.')]

    print(f'_load_localdir:{len(subjects)} subjects loaded')

    for subject in subjects:
        assessors = _load_localdir_subject_assessors(rootdir, project, subject)
        data.extend(assessors)

    df = pd.DataFrame(data)

    return df


def _load_localdir_subject_assessors(rootdir, project, subject):
    data = []

    assessors = os.listdir(f'{rootdir}/projets/{project}/ASSESSORS/{subject}')

    for assessor in assessors:
        print(f'_load_localdir_assessor:{assessor}')
        data.append(_load_localdir_assessor(rootdir, project, subject, assessor))

    return data


def _load_localdir_scan(rootdir, project, subject, session, scan):
    print('TBD')
    return


def _load_localdir_assessor(rootdir, project, subject, assessor):
    filename = f'{rootdir}/projects/{project}/ASSESSORS/{subject}/{assessor}/dax.txt'

    print(f'_load_info:{filename}')
    info = _load_info(filename)
    return info


def _load_info(filename):
    info = {}
    rows = []

    # Load from .txt file
    try:
        with open(filename) as f:
            rows = f.readlines()

        for r in rows:
            (k, v) = r.strip().replace('=', ',').split(',')
            info[k] = v
    except ValueError:
        logger.error(f'cannot load file:{filename}')
        return {}

    return info


if __name__ == '__main__':
    rootdir = os.environ["DAXROOTDIR"]
    project = sys.argv[1]

    print(rootdir, project)
    run(rootdir, project)
