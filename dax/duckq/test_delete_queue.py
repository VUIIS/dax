import os
import sys

from dax.duckq.taskqueue import TaskQueue


def run(rootdir, project):
    tq = TaskQueue(f'{rootdir}/db/dax.duckdb')
    tq.delete_taskqueue()


if __name__ == '__main__':
    rootdir = os.environ["DAXROOTDIR"]

    run(rootdir)
