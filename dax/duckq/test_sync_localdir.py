import os, sys
import glob

import pandas as pd

from dax.duckq.projectinfo import load_localdir
from dax.duckq.taskqueue import TaskQueue
from dax.duckq.projectinfo import add_assessor_localdir

# Compare assessors.tsv to localdir
# Compare assessors in duckdb taskqueue to assessors.tsv
# Delete duplicates in taskqueue (only if not in localdir)
# Import assessors form disk that are missing in assessors.tsv,
# also compare to taskqueue (include "DELETEME")


def run(rootdir, project):
    # Load each source
    t_assessors = _load_tsv(rootdir, project)
    print(f'tsv:{len(t_assessors)}')

    q_assessors = _load_taskqueue(rootdir, project)
    print(f'queue:{len(q_assessors)}')

    d_assessors = _load_localdir(rootdir, project)
    print(f'dir:{len(d_assessors)}')

    d_assessors['PROCTYPE'] = d_assessors['ASSR'].str.split('-x-').str[3]
    q_assessors['PROCTYPE'] = q_assessors['ASSR'].str.split('-x-').str[3]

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
    d_dupes = d_assessors[d_assessors.duplicated(subset=['PROCTYPE', 'INPUTLIST'], keep=False)]
    if len(d_dupes) == 0:
        print('no duplicates in localdir')
    else:
        print(f'localdir duplicates:{len(d_dupes)}')
        d_dupes = d_dupes.sort_values(by=['ASSR'])
        print(d_dupes[['ASSR', 'PROCSTATUS']])

    print(f'calling _clean_localdir_assessors:{rootdir}:{project}')
    _cleanup_localdir_assessors(rootdir, project)

    print(f'_import_localdir_assessors:{rootdir}:{project}')
    _import_localdir_assessors(rootdir, project)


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

    #print(info)

    #print('filling info')

    if 'SUBJECT' not in info:
        info['SUBJECT'] = info['ASSR'].split('-x-')[1] 

    if 'SESSION' not in info:
        info['SESSION'] = info['ASSR'].split('-x-')[2]

    if 'PROCTYPE' not in info:
        info['PROCTYPE'] = info['ASSR'].split('-x-')[3]

    if 'TIMEREQ' not in info:
        info['TIMEREQ'] = info.get('WALLTIME', '')

    if 'JOBSTARTTIME' not in info:
        info['JOBSTARTTIME'] = info.get('JOBSTART', '')

    if 'JOBENDTIME' not in info:
        info['JOBENDTIME'] = info.get('JOBEND', '')

    #if 'INPUTS' not in info:
    #    info['INPUTS'] = info.get('INPUTLIST', '')

    if 'PROCVERSION' not in info:
        info['PROCVERSION'] = info.get('YAMLFILE', '')

    #print(info)
    print(f'TBD:calling add_assessor_localdir:{rootdir}:{info["ASSR"]}')
    #print(info)
    #add_assessor_localdir(rootdir, info)


def _import_localdir_assessors(rootdir, project):
    # import from localdir to tsv, skip any already existing, only new
    local_paths = glob.glob(f'{rootdir}/projects/{project}/ASSESSORS/*/*')
    local_list = sorted([os.path.basename(x) for x in local_paths])
    print(f'{len(local_list)} assessors found in local directory')

    tsv_list = sorted(list(_load_tsv(rootdir, project).ASSR))
    print(f'{len(tsv_list)} assessors found in .tsv file')

    import_list = sorted(list(set(local_list) - set(tsv_list)))
    print(f'{len(import_list)} assessors need import from local directory to .tsv file')

    # Get q assessors to help complete records
    dfq = _load_taskqueue(rootdir, project)

    for x in import_list:
        subject = x.split('-x-')[1]
        info = _load_localdir_assessor(rootdir, project, subject, x)

        # Try to complete info with taskq
        try:
            rec = dfq.loc[dfq.ASSR == x].iloc[0]
            info = _copy_taskqueue_info(rec, info)
        except Exception as err:
            pass

        _import_assessor_localdir(rootdir, info)

def _copy_taskqueue_info(rec, info):
    assr = info['ASSR']

    if 'INPUTLIST' not in info:
        #print(f'copying INPUTLIST:{assr}')
        info['INPUTLIST'] = rec['INPUTLIST']

    if 'PROCSTATUS' not in info:
        #print(f'copying PROCSTATUS:{assr}')
        info['PROCSTATUS'] = rec['PROCSTATUS']

    if 'VAR2VAL' not in info:
        #print(f'copying VAR2VAL:{assr}')
        info['VAR2VAL'] = rec['VAR2VAL']

    if 'USERINPUTS' not in info:
        #print(f'copying USERINPUTS:{assr}')
        info['USERINPUTS'] = rec['USERINPUTS']

    if 'WALLTIME' not in info:
        #print(f'copying WALLTIME:{assr}')
        info['WALLTIME'] = rec['WALLTIME']

    if 'MEMREQ' not in info:
        #print(f'copying MEMREQ:{assr}')
        info['MEMREQ'] = rec['MEMREQ']

    if 'JOBID' not in info:
        #print(f'copying JOBID:{assr}')
        info['JOBID'] = rec['JOBID']

    if 'YAMLFILE' not in info:
        #print(f'copying YAMLFILE:{assr}')
        info['YAMLFILE'] = rec['YAMLFILE']

    return info


def _cleanup_localdir_assessors(rootdir, project):
    # clean from localdir any failed jobs not in tsv
    local_paths = glob.glob(f'{rootdir}/projects/{project}/ASSESSORS/*/*')
    local_paths = [x for x in local_paths if os.path.exists(f'{x}/JOB_FAILED.txt')]
    local_list = sorted([os.path.basename(x) for x in local_paths])
    print(f'{len(local_list)} failed assessors found in local directory')

    tsv_list = sorted(list(_load_tsv(rootdir, project).ASSR))
    print(f'{len(tsv_list)} assessors found in .tsv file')

    cleanup_list = sorted(list(set(local_list) - set(tsv_list)))
    print(f'{len(cleanup_list)} assessors need cleanup')

    for x in cleanup_list:
        subject = x.split('-x-')[1]
        print(f'{rootdir}/projects/{project}/ASSESSORS/{subject}/{x}')


if __name__ == '__main__':
    rootdir = os.environ["DAXROOTDIR"]
    project = sys.argv[1]

    print(rootdir, project)

    run(rootdir, project)

 
# Run cleanup list with:
# xargs -d '\n' rm -rf < ~/jobfailed_to_be_deleted.txt 

