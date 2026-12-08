import os, sys

from dax.duckq.taskqueue import TaskQueue
from dax.duckq.projectinfo import update_assessor_localdir


def _reset_assessor(rootdir, project, assr):
    updates = {
        'PROCSTATUS': 'NEED_INPUTS',
        'QCSTATUS': 'Job Pending',
        'JOBNODE': '',
        'JOBSTARTTIME': '',
        'JOBENDTIME': '',
        'TIMEREQ': '',
        'MEMREQ': '',
        'TIMEUSED': '',
        'MEMUSED': '',
        'YAMLFILE': '',
        'USERINPUTS': '',
    }
    update_assessor_localdir(
        rootdir,
        project,
        assr,
        updates
    )


def _reset_task(rootdir, assr):
    tq = TaskQueue(f'{rootdir}/db/dax.duckdb')
    tq.delete_task(assr)


def _retry(rootdir, assr):
    project, subject, _ = assr.split('-x-', 2)
    task_dir = f'{rootdir}/projects/{project}/ASSESSORS/{subject}/{assr}'

    print(f'TBD:delete task dir:{task_dir}')
    #delete_task_dirs(task_dir)

    print(f'reset assessor in .tsv:{assr}')
    #_reset_assessor(rootdir, project, assr)

    print(f'TBD:delete assessor from taskqueue:{assr}')
    #_reset_task(rootdir, assr)


if __name__ == '__main__':
    rootdir = os.environ["DAXROOTDIR"]
    assr = sys.argv[1]

    _retry(rootdir, assr)
