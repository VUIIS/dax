import os, sys

import pandas as pd


# Here we get data from other files and insert into the .tsv 
# files for subjects/sessions/scans/assessors.
# We load any missing demographics and any additional
# covariates that we want to use in pipelines.

# save script showing input files loaded into .tsv

# D3: inflammation markers, 

# REMBRANDT: relapse?? what else?

# DepMIND3: ???

# For scans/session, we want to apply a map or rule or script for relabeling,
# e.g. for all session label ending in "a" set type to Baseline,
# e.e.g for all scan where description matches, set scan type.


def _read_tsv(filename):
    df = pd.read_csv(filename, sep="\t" )
    return df


def _save_tsv(df, filename):
    pass


def _load(tsvdir):
    data = {}
    tables = ['subjects', 'sessions', 'scans', 'assessors']

    for t in tables:
        data[t] = _read_tsv(f'{tsvdir}/{t}.tsv').fillna('')
        print(t, len(data[t]))

    return data

def update(tsvdir):
    data = _load(tsvdir)

    for k, df in data.items():
        print(k, len(df))
        print(df.head())


if __name__ == '__main__':
    tsvdir = sys.argv[1]

    update(tsvdir)
