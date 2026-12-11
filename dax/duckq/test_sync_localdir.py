''' Compare assessors.tsv to localdir '''
import os, sys
import glob

import pandas as pd

from dax.duckq.projectinfo import load_localdir
from dax.duckq.taskqueue import TaskQueue
from dax.duckq.projectinfo import add_assessor_localdir


def run(rootdir, project, import_orphans=False):
    # Load each source
    t_assessors = _load_tsv(rootdir, project)
    print(f'tsv:{len(t_assessors)}')

    q_assessors = _load_taskqueue(rootdir, project)
    print(f'queue:{len(q_assessors)}')

    d_assessors = _load_localdir(rootdir, project)
    print(f'dir:{len(d_assessors)}')

    d_assessors['PROCTYPE'] = d_assessors['ASSR'].str.split('-x-').str[3]
    q_assessors['PROCTYPE'] = q_assessors['ASSR'].str.split('-x-').str[3]

    #print('Finding duplicates (same proctype/inputs)')

    # Show duplicates in tsv
    t_dupes = t_assessors[t_assessors.duplicated(subset=['PROCTYPE', 'INPUTS'], keep=False)]
    if len(t_dupes) == 0:
        print('no duplicates in tsv')
    else:
        print(f'tsv duplicates:{len(t_dupes)}')
        t_dupes = t_dupes.sort_values(by=['ASSR'])
        print(t_dupes[['ASSR', 'PROCSTATUS']])

    # Show duplicates in q
    q_dupes = q_assessors[q_assessors.duplicated(subset=['PROCTYPE', 'INPUTLIST'], keep=False)]
    if len(q_dupes) == 0:
        print('no duplicates in taskqueue')
    else:
        print(f'taskqueue duplicates:{len(q_dupes)}')
        q_dupes = q_dupes.sort_values(by=['ASSR'])
        print(q_dupes[['ASSR', 'PROCSTATUS']])

    # Show duplicates in d
    d_assessors = d_assessors.dropna(subset=['INPUTLIST'])
    d_dupes = d_assessors[d_assessors.duplicated(subset=['PROCTYPE', 'INPUTLIST'], keep=False)]
    if len(d_dupes) == 0:
        print('no duplicates in localdir')
    else:
        print(f'localdir duplicates:{len(d_dupes)}')
        d_dupes = d_dupes.sort_values(by=['ASSR'])
        print(d_dupes[['ASSR', 'PROCTYPE', 'PROCSTATUS', 'INPUTLIST']])

    # Show orphaned directories, no entry in .tsv
    _show_orphans_localdir(rootdir, project)

    if import_orphans:
        print(f'import orphans localdir:{rootdir}:{project}')
        _import_orphans_localdir(rootdir, project)


def _load_tsv(rootdir, project):
    filename = f'{rootdir}/projects/{project}/DAX/assessors.tsv'

    df = pd.read_csv(filename, sep="\t", dtype=str)

    return df


def _load_taskqueue(rootdir, project):
    filename = f'{rootdir}/db/dax.duckdb'

    df = TaskQueue(filename).load_taskqueue()

    df = df[df['PROJECT'] == project]

    return df


def _load_localdir(rootdir, project):
    df = None
    data = []

    subjects = os.listdir(f'{rootdir}/projects/{project}/ASSESSORS')
    subjects = [x for x in subjects if not x.startswith('.')]

    #print(f'_load_localdir:{len(subjects)} subjects loaded')

    for subject in subjects:
        assessors = _load_localdir_subject_assessors(rootdir, project, subject)
        data.extend(assessors)

    df = pd.DataFrame(data)

    return df


def _load_localdir_subject_assessors(rootdir, project, subject):
    data = []

    assessors = os.listdir(f'{rootdir}/projects/{project}/ASSESSORS/{subject}')

    for assessor in assessors:
        #print(f'_load_localdir_assessor:{assessor}')
        data.append(_load_localdir_assessor(rootdir, project, subject, assessor))

    return data


def _load_localdir_scan(rootdir, project, subject, session, scan):
    print('TBD')
    return


def _load_localdir_assessor(rootdir, project, subject, assessor):
    info = {}
    dax_file = f'{rootdir}/projects/{project}/ASSESSORS/{subject}/{assessor}/dax.txt'
    res_file = f'{rootdir}/projects/{project}/ASSESSORS/{subject}/{assessor}/results.txt'

    if os.path.exists(dax_file):
        info = _load_info(dax_file)
    elif os.path.exists(res_file):
        info = _load_info(res_file)
    else:
        info =  {
            'PROJECT': project,
            'ASSR': assessor,
            'PROCSTATUS':'RUNNING',
        }

    return info


def _load_info(filename):
    info = {}
    rows = []

    #print(f'_load_info:{filename}')

    # Load from .txt file
    with open(filename) as f:
        rows = f.readlines()

    for r in rows:
        (k, v) = r.split('=', 1)
        info[k] = v.strip()

    return info


def _import_assessor_localdir(rootdir, info):
    print(f'TBD:add_assessor_localdir:{rootdir}:{info["ASSR"]}')
    #add_assessor_localdir(rootdir, info)


def _import_orphans_localdir(rootdir, project):
    # import from localdir to tsv, skip any already existing, only new
    import_list = _orphans_localdir(rootdir, project)
    print(f'{len(import_list)} assessors need import from local directory to .tsv file')

    # Get q assessors to help complete records
    dfq = _load_taskqueue(rootdir, project)

    for x in import_list:
        subject = x.split('-x-')[1]
        info = _load_localdir_assessor(rootdir, project, subject, x)
        _import_assessor_localdir(rootdir, info)


def _orphans_localdir(rootdir, project):
    # Load assesors from local dirs
    local_paths = glob.glob(f'{rootdir}/projects/{project}/ASSESSORS/*/*')
    local_list = sorted([os.path.basename(x) for x in local_paths])

    # Load assessors from .tsv file
    tsv_list = sorted(list(_load_tsv(rootdir, project).ASSR))

    # Get local missing from tsv
    return sorted(list(set(local_list) - set(tsv_list)))


def _show_orphans_localdir(rootdir, project):
    orphans = _orphans_localdir(rootdir, project)

    if len(orphans) == 0: 
        print('no assessors found in local directory that are not in .tsv file ')
    else:
        print(f'{len(orphans)} assessors found in local directory that are not in .tsv file')

    for x in orphans:
        subject = x.split('-x-')[1]
        print(f'{rootdir}/projects/{project}/ASSESSORS/{subject}/{x}')


if __name__ == '__main__':
    rootdir = os.environ["DAXROOTDIR"]
    project = sys.argv[1]

    print(rootdir, project)

    run(rootdir, project)

 
# Run cleanup list with:
# xargs -d '\n' rm -rf < ~/jobfailed_to_be_deleted.txt 
# xargs -d '\n' rm -rf < ~/orphans_delete_list.txt
