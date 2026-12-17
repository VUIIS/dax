import os, sys, shutil

from dax.duckq.taskqueue import TaskQueue
from dax.duckq.projectinfo import update_assessor_localdir, load_localdir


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

    print(f'delete task dir:{task_dir}')
    shutil.rmtree(task_dir)

    print(f'reset assessor in .tsv:{assr}')
    _reset_assessor(rootdir, project, assr)

    print(f'delete assessor from taskqueue:{assr}')
    _reset_task(rootdir, assr)

def _retry_failed(rootdir, project, proctype):

    assessors = load_localdir(rootdir, project)['assessors']
    assessors = [x for x in assessors if ((x['PROCTYPE'] == proctype) and (x['PROCSTATUS'] == 'JOB_FAILED'))]

    print(f'{project}:{proctype}found {len(assessors)} failed assessors')
    for a in assessors:
        assr = a['ASSR']
        print(f'retry:{assr}')
        _retry(rootdir, assr)


if __name__ == '__main__':
    rootdir = os.environ["DAXROOTDIR"]
    project = sys.argv[1]
    proctype = sys.argv[2]

    _retry_failed(rootdir, project, proctype)
