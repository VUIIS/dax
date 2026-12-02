import logging

from ..rcq.projectinfo import load_project_info


logger = logging.getLogger('dax')


def _read_tsv(filename):
    df = pd.read_csv(filename, sep="\t" )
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
    assrs['full_path'] = \
        'projects/' + \
        assrs['PROJECT'] + \
        '/ASSESSORS/' + \
        assrs['SUBJECT'] + '/' + \
        assrs['ASSR']

    # Decode inputs
    records = assrs.to_dict('records')
    for i, r in enumerate(records):
        inputs = r['INPUTS']
        if isinstance(inputs, str):
            try:
                records[i]['INPUTS'] = decode_inputs(inputs)
            except Exception as err:
                records[i]['INPUTS'] = {}
                continue

    records = [x for x in records if x['INPUTS']]

    info['assessors'] = records

    # Quick access information
    info['all_sessions'] = list(set([x['SESSION'] for x in info['scans']]))
    info['all_subjects'] = list(set([x['SUBJECT'] for x in info['scans']]))
    info['name'] = project

    return info
