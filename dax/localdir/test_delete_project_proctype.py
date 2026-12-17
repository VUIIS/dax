import os, sys
import fcntl

import pandas as pd


def delete_assessors_localdir(rootdir, project, proctype):
    filepath = f'{rootdir}/projects/{project}/DAX/assessors.tsv'

    with open(filepath+".lock", "w", newline="") as lock_file:
        # Exclusive lock on lock file
        fcntl.flock(lock_file, fcntl.LOCK_EX)

        try:
            df = pd.read_csv(filepath, sep="\t", dtype=str)

            print(df.value_counts(subset=['PROJECT', 'PROCTYPE']))

            print(f'finding matches for {project=} and {proctype=}')
            matches = df.loc[
                (df['PROJECT'] == project) &
                (df['PROCTYPE'] == proctype)
            ]
            if len(matches) == 0:
                print('no assessors found to be deleted')
                return

            print(f'deleting:{len(matches)} of {len(df)}')
  
            # Delete matching
            df = df.loc[~(
                (df['PROJECT'] == project) &
                (df['PROCTYPE'] == proctype)
            )]

            print(f'saving:{len(df)}')

            # Write to file
            with open(filepath, "w") as f:
                df.to_csv(f, sep="\t", index=False)
        finally:
            # release file lock
            fcntl.flock(lock_file, fcntl.LOCK_UN)

if __name__ == '__main__':
    rootdir = sys.argv[1]
    project = sys.argv[2]
    proctype = sys.argv[3]

    delete_assessors_localdir(rootdir, project, proctype)
