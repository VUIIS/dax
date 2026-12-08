import os
import sys

from dax.duckq.taskqueue import TaskQueue


def run(rootdir):
    tq = TaskQueue(f'{rootdir}/db/dax.duckdb')
    tq.delete_deleteme()


if __name__ == '__main__':
    rootdir = os.environ["DAXROOTDIR"]

    run(rootdir)
