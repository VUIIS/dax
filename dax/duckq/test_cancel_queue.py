import os, sys, shutil
import glob
import subprocess

import pandas as pd

from dax.duckq.taskqueue import TaskQueue
from dax.duckq.projectinfo import update_assessor_localdir


# for each task in taskqueue that is RUNNING:
#   -cancel slurm job by jobid
#   -delete record from taskq
#   -delete assr from disk
#   -update assessor in tsv to NEED_INPUTS


def run(rootdir, project):
    tq = TaskQueue(f'{rootdir}/db/dax.duckdb')
    df = tq.load_taskqueue()
    df = df[df['PROJECT'] == project]

    print(f'queue:{len(df)}')

    for i, task in df.iterrows():
        assr = task['ASSR']
        status = task['PROCSTATUS']
        jobid = task['JOBID']
        subj = assr.split('-x-')[1]

        if status == 'RUNNING':
            print(f'{i}:cancel running job:{assr}:{jobid}')
            _cancel_task(task)

            # delete local directory
            assr_path = f'{rootdir}/projects/{project}/ASSESSORS/{subj}/{assr}'
            print(f'deleting from disk:{assr_path}')
            shutil.rmtree(assr_path)

        if status in ['RUNNING', 'QUEUED']:
            #delete record from taskq
            print(f'deleting from taskqueue:{assr}')
            tq.delete_task(assr)

            # update in tsv
            updates = {'PROCSTATUS': 'NEED_INPUTS'}
            print(f'set to NEED_INPUTS in tsv:{assr}')
            update_assessor_localdir(
                rootdir,
                project,
                assr,
                updates
            )
        else:
            print(f'{i}:skipping, {task["PROCSTATUS"]}:{task["ASSR"]}')
            pass


def _cancel_task(info):
    assr = info['ASSR']
    jobid = info['JOBID']

    try:
        subprocess.run(["scancel", jobid])
        print(f'{assr}:slurm job canceled:{jobid=}')
    except subprocess.CalledProcessError:
        print(f'{assr}:error running scancel:{jobid=}')


if __name__ == '__main__':
    rootdir = os.environ["DAXROOTDIR"]
    project = sys.argv[1]

    print(rootdir, project)

    run(rootdir, project)
