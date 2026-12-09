from dax.duckq.taskqueue import TaskQueue


def show_status(rootdir, projects=None, show_queue=False, show_assessors=False, show_analyses=False):

    dbfile = f'{rootdir}/db/dax.duckdb'

    # Load data from database file
    db = TaskQueue(dbfile)
    q = db.load_taskqueue()

    #a = data['assessors']
    #g = data['analyses']

    print(f'{projects=}')
    if projects:
        _projects = projects.split(',')
        q = q[q['PROJECT'].isin(_projects)]

    # TODO: show assr counts by project/proctype/status to show progress of processing

    if len(q) == 0:
        print('Nothing in the SLURM queue')
    else:
        # TODO: show queue counts by project/proctype/status
        q = q[q.PROCSTATUS != 'COMPLETE']
        print(f'{len(q)} jobs in the SLURM queue')
        print(q.PROCSTATUS.value_counts().to_string())

    if len(q) > 0 and show_queue:
        # Show the queue
        q = q[q.PROCSTATUS != 'COMPLETE']
        print(q[['ASSR', 'PROCSTATUS', 'JOBSTARTTIME', 'JOBENDTIME']])

    #if len(a) > 0 and show_assessors:
    #    # Get assessors
    #    print('show running assessors')

        # Show Some counts
    #    print(a.QCSTATUS.value_counts().to_string())
    #    print(a.PROCSTATUS.value_counts().to_string())

        # Show running statuses
    #    a = a[a.PROCSTATUS == 'JOB_RUNNING']
    #    print(a[['ASSR', 'PROCSTATUS']])

    #if len(g) > 0 and show_analyses:
    #    print('show analyses')
    #    print(g)