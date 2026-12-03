import logging
import fcntl
import json

import pandas as pd

from ..rcq.projectinfo import load_project_info
from ..XnatUtils import decode_inputs, get_interface


logger = logging.getLogger('dax')


def _read_tsv(filename):
    df = pd.read_csv(filename, sep="\t" , dtype=str)
    return df


def _load_tsvdir(dirname):
    data = {}
    tables = ['subjects', 'sessions', 'scans', 'assessors']

    for t in tables:
        data[t] = _read_tsv(f'{dirname}/{t}.tsv').fillna('')
        print(t, len(data[t]))

    return data


def _tsvdir(rootdir, project):
    return f'{rootdir}/projects/{project}/DAX'


def load_xnat(project):
    info = {}

    with get_interface() as xnat:
        info = load_project_info(xnat, project)

    return info


def load_localdir(rootdir, project):
    info = {}
    tsv_dir = _tsvdir(rootdir, project)

    logger.info(f'loading project info from localdir:{tsv_dir}')

    data = _load_tsvdir(tsv_dir)

    # Scans
    scans = data['scans']
    scans['full_path'] = \
        'projects/' + \
        scans['PROJECT'].astype(str) + \
        '/SCANS/' + \
        scans['SUBJECT'].astype(str) + '/' + \
        scans['SESSION'].astype(str) + '/' + \
        scans['SCANID'].astype(str) + '-x-' + \
        scans['SCANTYPE'].astype(str) + '-x-' + \
        scans['DESCRIP'].astype(str)

    # Convert to list of dicts instead of df
    info['scans'] = scans.to_dict('records')

    # Assessors
    assrs = data['assessors']
    logger.debug(f'assrs loaded {len(assrs)}')

    assrs['full_path'] = \
        'projects/' + \
        assrs['PROJECT'] + \
        '/ASSESSORS/' + \
        assrs['SUBJECT'] + '/' + \
        assrs['ASSR']

    # Decode inputs
    records = assrs.to_dict('records')
    logger.debug(f'records loaded {len(records)}')

    for i, r in enumerate(records):
        inputs = r['INPUTS']
        if isinstance(inputs, str):
            try:
                records[i]['INPUTS'] = decode_inputs(inputs)
            except Exception as err:
                print(f'decode failed:{r['ASSR']}')
                records[i]['INPUTS'] = {}
                continue

    print([x for x in records if not x['INPUTS']])

    records = [x for x in records if x['INPUTS']]

    logger.debug(f'records with inputs {len(records)}')

    info['assessors'] = records

    # Quick access information
    info['all_sessions'] = list(set([x['SESSION'] for x in info['scans']]))
    info['all_subjects'] = list(set([x['SUBJECT'] for x in info['scans']]))
    info['name'] = project
    info['rootdir'] = rootdir

    return info


def add_assessor_localdir(rootdir, info):
    project = info['PROJECT']
    dirpath = _tsvdir(rootdir, project)
    filepath = f'{dirpath}/assessors.tsv'

    # Copy so we can edit
    _assessor = info.copy()

    # Encode inputs from dict to string
    _assessor['INPUTS'] = json.dumps(_assessor['INPUTS'])

    # Append to .tsv file
    with open(filepath+".lock", "w", newline="") as lock_file:
        # Exclusive lock on lock file
        fcntl.flock(lock_file, fcntl.LOCK_EX)

        try:
            # Check for existing row
            logger.debug(f'check for existing row:{filepath}')
            df = pd.read_csv(filepath, sep="\t", dtype=str)
            matches = df.loc[
                (df['PROJECT'] == _assessor['PROJECT']) &
                (df['PROCTYPE'] == _assessor['PROCTYPE']) &
                (df['INPUTS'] == _assessor['INPUTS'])
            ]
            if len(matches) > 0:
                logger.error('add assessor failed, found existing PROCTYPE/INPUTS')
                return
   
            # Append
            _assr = _assessor['ASSR']
            logger.debug(f'appending:{_assr}:{filepath}')
            df = pd.concat([
                df,
                pd.DataFrame([_assessor])
            ])

            # Write file
            df.to_csv(filepath, sep="\t", index=False)
            logger.debug(f'finished appending:{_assr}:{filepath}')
        finally:
            # release file lock
            fcntl.flock(lock_file, fcntl.LOCK_UN)


def update_procstatus_localdir(rootdir, info, procstatus):
    project = info['PROJECT']
    dirpath = _tsvdir(rootdir, project)
    filepath = f'{dirpath}/assessors.tsv'

    with open(filepath+".lock", "w", newline="") as lock_file:
        # Exclusive lock on lock file
        fcntl.flock(lock_file, fcntl.LOCK_EX)

        try:
            # Read file
            df = pd.read_csv(filepath, sep="\t", dtype=str)

            # Set value
            df.loc[
                (df['ASSR'] == info['ASSR']), 
                'PROCSTATUS'
            ] = procstatus

            # Write file
            df.to_csv(filepath, sep="\t", index=False)
        finally:
            # release file lock
            fcntl.flock(lock_file, fcntl.LOCK_UN)


def update_qcstatus_localdir(rootdir, assessor, qcstatus):
    project = info['PROJECT']
    dirpath = _tsvdir(rootdir, project)
    filepath = f'{dirpath}/assessors.tsv'

    with open(filepath+".lock", "w", newline="") as lock_file:
        # Exclusive lock on lock file
        fcntl.flock(lock_file, fcntl.LOCK_EX)

        try:
            # Read file
            df = pd.read_csv(filepath, sep="\t", dtype=str)

            # Set value
            df.loc[
                (df['ASSR'] == info['ASSR']), 
                'QCSTATUS'
            ] = qcstatus

            # Write file
            df.to_csv(filepath, sep="\t", index=False)
        finally:
            # release file lock
            fcntl.flock(lock_file, fcntl.LOCK_UN)


def update_assessor_localdir(rootdir, project, assessor, updates):
    dirpath = _tsvdir(rootdir, project)
    filepath = f'{dirpath}/assessors.tsv'

    with open(filepath+".lock", "w", newline="") as lock_file:
        # Exclusive lock on lock file
        fcntl.flock(lock_file, fcntl.LOCK_EX)

        try:
            # Read file
            df = pd.read_csv(filepath, sep="\t", dtype=str)

            for k, v in updates.items():
                df.loc[df.ASSR == assessor, k] = v

            # Write file
            df.to_csv(filepath, sep="\t", index=False)
        finally:
            # release file lock
            fcntl.flock(lock_file, fcntl.LOCK_UN)


def update_procstatus_xnat(info, procstatus):
    xsitype = info['xsitype']

    with get_interface() as xnat:
        assr = xnat.select_assessor(
            info['PROJECT'],
            info['SUBJECT'],
            info['SESSION'],
            info['ASSR']
        )

        assr.attrs.set(
            f'{+xsitype}/procstatus',
            procstatus
        )

def update_qcstatus_xnat(info, qcstatus):
    xsitype = info['xsitype']

    with get_interface() as xnat:
        assr = xnat.select_assessor(
            info['PROJECT'],
            info['SUBJECT'],
            info['SESSION'],
            info['ASSR']
        )

        assr.attrs.set(
            f'{xsitype}/validation/status',
            qcstatus
        )
