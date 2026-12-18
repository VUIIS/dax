import logging

from ..rcq.projectinfo import load_project_info
from ..localdir.projectinfo import load_localdir, update_assessor_localdir, update_qcstatus_localdir, update_procstatus_localdir
from ..XnatUtils import decode_inputs, get_interface


logger = logging.getLogger('dax')


def load_xnat(project):
    info = {}

    with get_interface() as xnat:
        info = load_project_info(xnat, project)

    return info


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
