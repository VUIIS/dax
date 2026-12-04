import os, sys

import pandas as pd

from dax.duckq.projectinfo import load_localdir


# Load fmri_rest_v4 assessors, create column with SCANID, SCANTYPE of input fmri scan (scan_rest)
# Then print assessors grouped by SCANTYPE, i.e. all REST1 then all REST2 so we can separate them
# on disk.


def run(rootdir, project):
    data = {}

    data = load_localdir(rootdir, project)

    # scans
    dfs = pd.DataFrame(data['scans'])

    # fmri_rest_v4 assessors
    dfa = pd.DataFrame(data['assessors'])
    dfa = dfa[dfa['PROCTYPE'] == 'fmri_rest_v4']

    # Extract the rest scan full_path from INPUTS field
    dfa = dfa.apply(get_rest, axis=1)

    # Match on full_path with scans table to get the scan type column in assessors
    df = dfa.merge(dfs[['full_path', 'SCANTYPE']], left_on='REST', right_on='full_path')

    print(df)

    #for i, row in df.iterrows():
    #    run = ''
    #    if row['SCANTYPE'] == 'fMRI_REST1':
    #        run = 'run1'
    #    elif row['SCANTYPE'] == 'fMRI_REST2':
    #        run = 'run2'
    #    else:
    #        continue

    #    assr = row['ASSR']

    #    print(assr, row['SESSTYPE'], run)

    #    sesstype = row['SESSTYPE']

        #try:
        #    os.makedirs(f'/tmp/{sesstype}-{run}')
        #except:
        #    pass

        #src = f'/tmp/REMBRANDT-rest/{assr}'
        #dst = f'/tmp/{sesstype}-{run}/{assr}'

        #if os.path.exists(dst):
        #    print(f'already exists {dst}')
        #    continue
        #elif not os.path.exists(src):
        #    print(f'does not exist:{src}')
        #    continue

        #print(f'copying {src} to {dst}')
        #cmd = f'cp -r {src} {dst}'
        #print(cmd)
        #os.system(cmd)


def _load(tsvdir):
    data = {}
    tables = ['subjects', 'sessions', 'scans', 'assessors']

    for t in tables:
        data[t] = _read_tsv(f'{tsvdir}/{t}.tsv').fillna('')
        print(t, len(data[t]))

    return data


def _read_tsv(filename):
    df = pd.read_csv(filename, sep="\t" )
    return df


def get_rest(row):
    row['REST'] = row['INPUTS'].get('scan_rest')
    return row


if __name__ == '__main__':
    project = sys.argv[1]

    rootdir = os.environ["DAXROOTDIR"]

    run(rootdir, project)
