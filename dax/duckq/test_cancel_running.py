import os, sys
import glob
import subprocess

import pandas as pd

from dax.duckq.taskqueue import TaskQueue


# for each task in taskqueue that is RUNNING:
#   -cancel slurm job by jobid
#   -delete record from taskq
#   -delete assr from disk
#   -update assessor in tsv to NEED_INPUTS


def run(rootdir, project):
    # Load each source
    #t_assessors = _load_tsv(rootdir, project)
    #print(f'tsv:{len(t_assessors)}')

    q_assessors = _load_taskqueue(rootdir, project)
    print(f'queue:{len(q_assessors)}')

    #d_assessors = _load_localdir(rootdir, project)
    #print(f'dir:{len(d_assessors)}')

    #d_assessors['PROCTYPE'] = d_assessors['ASSR'].str.split('-x-').str[3]
    #q_assessors['PROCTYPE'] = q_assessors['ASSR'].str.split('-x-').str[3]

    for i, task in q_assessors.iterrows():
        if task['PROCSTATUS'] == 'RUNNING':
            #print(f'{i}:cancel running job:{task["ASSR"]}:{task["JOBID"]}')
            _cancel_task(task)
        else:
            #print(f'{i}:skipping job, {task["PROCSTATUS"]}:{task["ASSR"]}')
            pass


def _load_taskqueue(rootdir, project):
    filename = f'{rootdir}/db/dax.duckdb'

    df = TaskQueue(filename).load_taskqueue()

    df = df[df['PROJECT'] == project]

    return df


def _cancel_task(info):
    jobid = info['JOBID']

    try:
        subprocess.run(["scancel", jobid])
        print(f'slurm job canceled:{jobid=}')
    except subprocess.CalledProcessError:
        print(f'error running scancel:{jobid=}')


if __name__ == '__main__':
    rootdir = os.environ["DAXROOTDIR"]
    project = sys.argv[1]

    print(rootdir, project)

    run(rootdir, project)
