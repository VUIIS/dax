import os, sys

import pandas as pd

from dax.duckq.projectinfo import load_localdir


# Load fmri_rest_v4 assessors, create column with SCANID, SCANTYPE of input fmri scan (scan_rest).
# Then link to fmri_rest_denoise by linked assessor for fmri_rest_v4 INPUT.
# Then print assessors grouped by SCANTYPE, i.e. all REST1 then all REST2 so we can separate them
# on disk.


def run(rootdir, project):
    # Link rest scan to rest assr to to fmri_rest_denoise to get scantype
    data = {}

    data = load_localdir(rootdir, project)

    # scans
    dfs = pd.DataFrame(data['scans'])

    # assessors
    dfa = pd.DataFrame(data['assessors'])

    # fmri_rest_v4 assessors
    dfa1 = dfa[dfa['PROCTYPE'] == 'fmri_rest_v4']

    # fmri_rest_denoise_v1 assessors
    dfa2 = dfa[dfa['PROCTYPE'] == 'fmri_rest_denoise_v1']

    # Extract the rest scan full_path from INPUTS field
    dfa1 = dfa1.apply(get_scan_rest, axis=1)

    # Extract the rest assr full_path from INPUTS field
    dfa2 = dfa2.apply(get_assr_rest, axis=1)

    # Set path with new name for merging
    dfa1['assr_path'] = dfa1['full_path']

    # Match rest scan full_path in scans table to get the scan columns
    dfa1 = dfa1[['SESSION', 'ASSR', 'assr_path', 'RESTSCAN']].merge(
        dfs[['full_path', 'SCANID', 'SCANTYPE']],
        left_on='RESTSCAN',
        right_on='full_path'
    )

    # Match to rest assessor to rest assr and rest scan columns
    df = dfa2[['SESSION', 'ASSR', 'assr_rest', 'RESTASSR']].merge(
        dfa1[['assr_path', 'SCANID', 'SCANTYPE']],
        left_on='RESTASSR',
        right_on='assr_path'
    )

    df = df[['ASSR',  'SCANTYPE', 'SCANID', 'assr_rest', ]]
    df['run'] = ''

    for i, row in df.iterrows():
        if row['SCANTYPE'] == 'fMRI_REST1':
            df.loc[i, 'run'] = 'run1'
        elif row['SCANTYPE'] == 'fMRI_REST2':
            df.loc[i, 'run'] = 'run2'
        else:
            print(f'{i}:nope:{row}')
            continue

    #for v in ['Baseline', 'Month08', 'Month16', 'Month24']:
    for r in ['run1', 'run2']:
        print(f'Baseline-{r}')
        assessors = df[(df['run'] == r) & (df['ASSR'].str.contains('a-x-fmri_rest_denoise_v1-x-'))]
        for i, row in assessors.iterrows():
            print(row['ASSR'])

        print(f'Month08-{r}')
        assessors = df[(df['run'] == r) & (df['ASSR'].str.contains('b-x-fmri_rest_denoise_v1-x-'))]
        for i, row in assessors.iterrows():
            print(row['ASSR'])

        print(f'Month16-{r}')
        assessors = df[(df['run'] == r) & (df['ASSR'].str.contains('c-x-fmri_rest_denoise_v1-x-'))]
        for i, row in assessors.iterrows():
            print(row['ASSR'])

        print(f'Month24-{r}')
        assessors = df[(df['run'] == r) & (df['ASSR'].str.contains('d-x-fmri_rest_denoise_v1-x-'))]
        for i, row in assessors.iterrows():
            print(row['ASSR'])

        print(f'Triggered-{r}')
        assessors = df[(df['run'] == r) & (df['ASSR'].str.contains('e-x-fmri_rest_denoise_v1-x-'))]
        for i, row in assessors.iterrows():
            print(row['ASSR'])


def _load(tsvdir):
    data = {}
    tables = ['subjects', 'sessions', 'scans', 'assessors']

    for t in tables:
        data[t] = _read_tsv(f'{tsvdir}/{t}.tsv').fillna('')
        print(t, len(data[t]))

    return data


def _read_tsv(filename):
    df = pd.read_csv(filename, sep="\t", dtype=str)
    return df


def get_scan_rest(row):
    row['RESTSCAN'] = row['INPUTS'].get('scan_rest')
    row['scan_rest'] = row['RESTSCAN'].split('/')[-1]
    return row


def get_assr_rest(row):
    row['RESTASSR'] = row['INPUTS'].get('assr_rest')
    row['assr_rest'] = row['RESTASSR'].split('/')[-1]
    return row


if __name__ == '__main__':
    project = sys.argv[1]

    rootdir = os.environ["DAXROOTDIR"]

    run(rootdir, project)
