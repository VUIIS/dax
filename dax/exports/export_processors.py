import os, sys
import logging
from datetime import datetime
import json
import yaml

import redcap


logger = logging.getLogger('dax')


def export(rc, dirname):

    os.makedirs(dirname, exist_ok=False)

    filename = f'{dirname}/processors.yaml'

    print('loading processors from REDCap')
    data = _load_processors(rc)

    print('saving yaml')
    with open(filename, "w", encoding="utf-8") as f:
        yaml.safe_dump(data, f)

    print('saving files')
    _save_files(data, dirname)


def _save_files(data, dirname):
    customs = [x for x in data if 'processor_yamlupload' in x]
    print(customs)


def _load_processors(rc):
    data = []
    def_field = rc.def_field
    keys = ['processor_yamlupload', 'processor_file', 'processor_filter', 'processor_args']

    rec = rc.export_records(
        forms=['processing'],
        fields=[def_field])

    rec = [x for x in rec if x['redcap_repeat_instrument'] == 'processing']

    # Only enabled processing
    rec = [x for x in rec if str(x['processing_complete']) == '2']

    for r in rec:
        d = {
            'project_id': r[def_field],
            'repeat_id': r['redcap_repeat_instance'],
        }
        for k in keys:
            if r.get(k, False):
                d[k] = r[k]

        data.append(d)

    return data


if __name__ == '__main__':
    outdir = sys.argv[1]
    API_URL = os.environ.get('API_URL', 'https://redcap.vumc.org/api/')
    API_KEY = os.environ['API_KEY_DAX_PROJECTS']

    rc = redcap.Project(API_URL, API_KEY)

    export(rc, outdir)

    print('DONE!')
