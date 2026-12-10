import os, shutil
import logging
import fcntl
import json

import pandas as pd

from ..rcq.projectinfo import load_project_info
from ..XnatUtils import decode_inputs, get_interface
from ..stats_localdir import load_stats_localdir


logger = logging.getLogger('dax')


def _read_tsv(filename):
    df = pd.read_csv(filename, sep="\t" , dtype=str)
    return df


def _load_tsvdir(dirname):
    data = {}
    tables = ['subjects', 'sessions', 'scans', 'assessors']

    for t in tables:
        data[t] = _read_tsv(f'{dirname}/{t}.tsv').fillna('')
        logger.info(f'.tsv loaded:{t}:{len(data[t])}')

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

    # Subjects
    info['subjects'] = data['subjects'].to_dict('records')

    # Sessions
    info['sessions'] = data['sessions'].to_dict('records')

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


def import_nifti_localdir(rootdir, project, subject, session, scanid, scantype, descrip, filename):
    # Copy file then add to scans.tsv, sessions.tsv, subjects.tsv
    dstdir = f'{rootdir}/projects/{project}/SCANS/{subject}/{session}/{scanid}-x-{scantype}-x-{descrip}'
    dst = f'{dstdir}/{os.path.basename(filename)}'
    print(f'{dst=}')

    if os.path.exists(dst):
        raise Exception('failed to import, destination file exists')

    os.makedirs(dstdir, exist_ok=True)
    shutil.copyfile(filename, dst)

    # Add to scans
    _import_scan(rootdir, project, subject, session, scanid, scantype, descrip)

    # Add to sessions
    _import_session(rootdir, project, subject, session)

    # Add to subjects
    _import_subject(rootdir, project, subject)


def _import_scan(rootdir, project, subject, session, scanid, scantype, descrip):
    dirpath = _tsvdir(rootdir, project)
    filepath = f'{dirpath}/scans.tsv'

    # Append to .tsv file
    with open(filepath+".lock", "w", newline="") as lock_file:
        # Exclusive lock on lock file
        fcntl.flock(lock_file, fcntl.LOCK_EX)

        try:
            # Check for existing row
            logger.debug(f'check for existing row:{filepath}')
            df = pd.read_csv(filepath, sep="\t", dtype=str)
            matches = df.loc[
                (df['PROJECT'] == project) &
                (df['SESSION'] == session) &
                (df['SCANID'] == scanid)
            ]
            if len(matches) > 0:
                logger.error('add scan failed, found existing PROJECT/SESSION/SCANID')
                return
   
            # Append
            logger.debug(f'appending:{session}:{scanid}:{filepath}')
            df = pd.concat([
                df,
                pd.DataFrame([{
                    'PROJECT': project,
                    'SUBJECT': subject,
                    'SESSION': session,
                    'SCANID': scanid,
                    'SCANTYPE': scantype,
                    'DESCRIP': descrip,
                    'QUALITY': 'usable',
                }])
            ])

            # Write file
            df.to_csv(filepath, sep="\t", index=False)
            logger.debug(f'finished appending:{session}:{scanid}:{filepath}')
        finally:
            # release file lock
            fcntl.flock(lock_file, fcntl.LOCK_UN)


def _import_session(rootdir, project, subject, session):
    dirpath = _tsvdir(rootdir, project)
    filepath = f'{dirpath}/sessions.tsv'

    # Append to .tsv file
    with open(filepath+".lock", "w", newline="") as lock_file:
        # Exclusive lock on lock file
        fcntl.flock(lock_file, fcntl.LOCK_EX)

        try:
            # Check for existing row
            logger.debug(f'check for existing row:{filepath}')
            df = pd.read_csv(filepath, sep="\t", dtype=str)
            matches = df.loc[
                (df['PROJECT'] == project) &
                (df['SESSION'] == session)
            ]
            if len(matches) > 0:
                logger.error('add session failed, found existing PROJECT/SESSION')
                return
   
            # Append
            logger.debug(f'appending:{session}:{filepath}')
            df = pd.concat([
                df,
                pd.DataFrame([{
                    'PROJECT': project,
                    'SUBJECT': subject,
                    'SESSION': session
                }])
            ])

            # Write file
            df.to_csv(filepath, sep="\t", index=False)
            logger.debug(f'finished appending:{session}:{filepath}')
        finally:
            # release file lock
            fcntl.flock(lock_file, fcntl.LOCK_UN)


def _import_subject(rootdir, project, subject):
    dirpath = _tsvdir(rootdir, project)
    filepath = f'{dirpath}/subjects.tsv'

    # Append to .tsv file
    with open(filepath+".lock", "w", newline="") as lock_file:
        # Exclusive lock on lock file
        fcntl.flock(lock_file, fcntl.LOCK_EX)

        try:
            # Check for existing row
            logger.debug(f'check for existing row:{filepath}')
            df = pd.read_csv(filepath, sep="\t", dtype=str)
            matches = df.loc[
                (df['PROJECT'] == project) &
                (df['ID'] == subject)
            ]
            if len(matches) > 0:
                logger.error('add subject failed, found existing PROJECT/SUBJECT')
                return
   
            # Append
            logger.debug(f'appending:{subject}:{filepath}')
            df = pd.concat([
                df,
                pd.DataFrame([{
                    'PROJECT': project,
                    'ID': subject
                }])
            ])

            # Write file
            df.to_csv(filepath, sep="\t", index=False)
            logger.debug(f'finished appending:{subject}:{filepath}')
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


def update_qcstatus_localdir(rootdir, info, qcstatus):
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
