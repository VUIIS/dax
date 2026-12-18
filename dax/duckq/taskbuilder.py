""" Task Builder for DAX using duckdb data with archive in localdir or xnat. 

Creates assessor with input artefacts.

Stops at NEEDS_RUN, ready for launch by launcher.

If any required files are missing, raises NEED_INPUTS.

Inputs is stored in database as a string, but should always be a dict after loaded
"""

import os
import logging
import json
import yaml
from datetime import date
from uuid import uuid4

import pandas as pd
import duckdb

from ..rcq.taskbuilder import _filter_labels, _filter_matches, _get_proctype
from ..task import JOB_PENDING, JOB_RUNNING
from ..task import NEED_INPUTS, NEED_TO_RUN, NO_DATA, RERUN, REPROC_RES_SKIP_LIST
from ..task import NeedInputsException, NoDataException
from ..XnatUtils import decode_inputs
from .taskqueue import TaskQueue
from . import projectinfo
from ..localdir.processors import load_from_yaml as load_from_yaml_localdir
from ..processors import load_from_yaml as load_from_yaml_xnat


logger = logging.getLogger('dax')


# TODO: handle JOB_RUNNING in assessors with lost task in taskqueue


class TaskBuilder(object):
    # Builds tasks and adds to queue

    def __init__(self, rootdir, create_enabled=True, build_enabled=True):
        self._rootdir = rootdir
        self._archive = 'localdir'
        self._dbfile = f'{rootdir}/db/dax.duckdb'
        self._yamldir = f'{rootdir}/processors'
        self.load_main_settings(f'{rootdir}/settings/main.yaml')
        self._db = TaskQueue(self._dbfile)
        self.load_processors()
        self._build_projects = self.projects_with_processing()
        self._create_enabled = create_enabled
        self._build_enabled = build_enabled

    def load_main_settings(self, filename):
        logger.debug(f'load main settings:{filename}')

        # Load settings from yaml file
        with open(filename, 'r', encoding='utf-8') as f:
            data = yaml.safe_load(f)

        self._archive = data.get('archive', self._archive)
        self._yamldir = data.get('yaml_dir', self._yamldir)

    def disable_create(self):
        self._create_enabled = False

    def disable_build(self):
        self._build_enabled = False

    def enable_create(self):
        self._create_enabled = True

    def enable_build(self):
        self._build_enabled = True

    def _project_info(self, project):
        '''Extract project info from data'''
        if self._archive == 'xnat':
            # archive is on xnat
            return projectinfo.load_xnat(project)
        else:
            # assume 'localdir'
            return projectinfo.load_localdir(self._rootdir, project)

    def _project_protocols(self, project):
        protocols = []

        _protocols = self._processors
        protocols =  _protocols[_protocols.PROJECT == project].to_dict('records')

        return protocols

    def update_all(self, only_session=None, only_projects=None):
        results = []
        projects = self._build_projects
        if only_projects:
            projects = [x for x in projects if x in only_projects]

        logger.debug(f'update_all:{projects=}')

        for p in projects:
            logger.debug(f'update:{p=}')
            try:
                r = self.update(p, only_session=only_session)
            except Exception as err:
                logger.error(f'failed to build project:{p}:{err}')
                import traceback
                traceback.print_exc()
                continue

            results.extend(r)

        logger.info('taskbuilder.update:DONE!')

        return results

    def update(self, project, only_session=None, only_subject=None):
        results = []

        if project not in self._build_projects:
            logger.info(f'no processing protocols found:{project}')
            return results

        logger.debug(f'loading processing protocols:{project}')
        protocols = self._load_protocols(project)

        if len(protocols) == 0:
            logger.debug(f'no processing protocols found:{project}')
            return results

        logger.debug(f'loaded {len(protocols)} protocols:{project}')

        info = self._project_info(project)

        logger.debug(f'project loaded, iterating protocols:{project}')

        # Iterate processing protocols
        for i, row in enumerate(protocols):
            filepath = row['FILE']

            logger.info(f'building:{project}:{filepath}')

            if row.get('ARGS', False):
                user_inputs = row.get('ARGS').replace('=', ':')
                logger.debug(f'overrides:{user_inputs}')
                rlist = user_inputs.strip().split('\r\n')
                rdict = {}
                for arg in rlist:
                    try:
                        key, val = arg.split(':', 1)
                        rdict[key] = val.strip()
                    except ValueError as e:
                        msg = f'invalid arg:{project}:{filepath}:{arg}:{e}'
                        raise Exception(msg)

                user_inputs = rdict
                logger.debug(f'user_inputs:{user_inputs}')
            else:
                user_inputs = None

            if row.get('FILTER', ''):
                include_filters = row['FILTER'].replace(' ', '').split(',')
            else:
                include_filters = []

            custom = row.get('CUSTOM', False)

            logger.debug(f'building processor:{filepath}')
            cur_results = self._build_processor(
                filepath,
                user_inputs,
                info,
                include_filters,
                custom=custom,
                only_session=only_session,
                only_subject=only_subject)

            results.extend(cur_results)

        return results

    def update_session(self, project, session):
        return self.update(project, only_session=session)

    def update_subject(self, project, subject):
        return self.update(project, only_subject=subject)

    def build_projects(self):
        return self._build_projects

    def _build_processor(self, filepath, user_inputs, info, include_filters, custom=False, only_session=None, only_subject=None):
        # Get lists of subjects/sessions for filtering
        results = []
        processor = None

        try:
            if self._archive == 'xnat':
                logger.debug(f'loading processor xnat:{filepath}')
                processor = load_from_yaml_xnat(
                    filepath,
                    user_inputs=user_inputs,
                    job_template=f'{self._rootdir}/templates/job_template_xnat.txt'
                )
            else:
                # assumer localdir
                logger.debug(f'loading processor localdir:{filepath}')
                processor = load_from_yaml_localdir(
                    filepath,
                    user_inputs=user_inputs,
                    job_template=f'{self._rootdir}/templates/job_template_localdir.txt'
                )
        except Exception as err:
            logger.warn(f'failed to load, cannot build:{filepath}:{err}')
            return results

        if not processor:
            logger.error(f'loading processor:{filepath}')
            return results

        if False:
            # TBD: handle SGP
            # Handle subject level processing
            pass
        else:
            # Handle session level processing

            if include_filters:
                # Get list of sessions to process
                include_sessions = _filter_labels(
                    info['all_sessions'], include_filters)
            else:
                include_sessions = info['all_sessions']

            if only_session:
                if only_session in include_sessions:
                    include_sessions = [only_session]
                else:
                    include_sessions = []

            logger.debug(f'include sessions={include_sessions}')

            # Apply the processor to filtered sessions
            for sess in sorted(include_sessions):
                cur_results = self._build_session_processor(processor, sess, info, custom=custom)
                results.extend(cur_results)

        return results

    def projects_with_processing(self):
        projects = []

        _protocols = self._processors
        if len(_protocols) > 0:
            projects = _protocols.PROJECT.unique()

        return projects

    def load_processors(self):
        data = []

        # Load project processors
        for p in os.listdir(f'{self._rootdir}/projects'):
            pfile = f'{self._rootdir}/projects/{p}/DAX/processors.yaml'
            if not os.path.exists(pfile):
                logger.debug(f'no project processors found:{p}')
                continue

            logger.debug(f'loading project processors:{pfile}')
            with open(pfile, 'r', encoding='utf-8') as f:
                pdata = yaml.safe_load(f)

            # Add project value
            for d in pdata:
                d['PROJECT'] = p

            data += pdata

        df = pd.DataFrame(data)

        logger.debug(f'loaded {len(df)} processor records')

        # Rename columns exported from REDCap
        df = df.rename(columns={
            'repeat_id': 'ID',
            'project_id': 'PROJECT',
            'processor_filter': 'FILTER',
            'processor_args': 'ARGS',
            'processor_file': 'FILE'
        })

        df = df.reindex(columns=['ID', 'PROJECT', 'FILTER', 'ARGS', 'FILE'], fill_value='')

        self._processors = df.astype(str).fillna('')
        return self._processors

    def _load_protocols(self, project):
        protocols = []
        yamldir = self._yamldir

        for p in self._project_protocols(project):
            # Initialize record with project
            d = {'PROJECT': project}

            # Find the yaml file
            if p.get('CUSTOM', ''):
                _filename = p['FILE']
                filepath = f'{project}/{_filename}'
            else:
                filepath = p['FILE']

            if not os.path.isabs(filepath):
                # Prepend lib location
                filepath = os.path.join(yamldir, filepath)

            if not os.path.isfile(filepath):
                logger.info(f'file not found:{filepath}')
                continue

            d['FILE'] = filepath
            d['TYPE'] = _get_proctype(d['FILE'])

            d['EDIT'] = 'edit'

            d['FILTER'] = p['FILTER']
            d['ARGS'] = p['ARGS']

            # Finally, add to our list
            protocols.append(d)

        return protocols

    def _build_session_processor(self, processor, session, project_info, custom=False):
        results = []

        # Get list of inputs sets (not yet matched with existing)
        inputsets = processor.parse_session_pd(session, project_info)

        logger.debug(f'{session}:{processor.name}')

        logger.debug(inputsets)
        for inputs in inputsets:
            if inputs == {}:
                # Blank inputs
                return

            # Get(create) assessor with given inputs and proc type
            info = self.get_session_assessor(project_info, session, processor, inputs)
            if not info:
                if not self._create_enabled:
                    # finished with this input set
                    logger.debug(f'no assessor found for this input set, create disabled, skipping')
                    continue
                else:
                    raise Exception('failed to get new assessor')

            # Check for undo
            if info['QCSTATUS'] == RERUN:
                # Undo and set to run
                logger.info(f'TBD:undoing task{info["ASSR"]}')
                #self._undo_task(assr)
                #info['PROCSTATUS'] = NEED_TO_RUN

            if info['PROCSTATUS'] in [NEED_TO_RUN, NEED_INPUTS]:
                if not self._build_enabled:
                    logger.debug(f'assessor ready for task queue but build is disabled, skipping')
                else:
                    try:
                        info = self._build_task(info, processor, project_info, custom=custom)
                        logger.debug(f'build task:{info["ASSR"]}:{info["PROCSTATUS"]}:{info["QCSTATUS"]}')
                    except Exception as err:
                        logger.info(f'build_task failed:{err}')
                        continue

                    logger.debug(f'{info}')
            else:
                logger.debug('already built:{}'.format(info['ASSR']))

            results.append(info)

        return results

    def _build_task(self, info, processor, project_info, custom=False):
        '''Build a task'''
        old_proc_status = info['PROCSTATUS']
        old_qc_status = info['QCSTATUS']

        try:
            var2val, inputlist = processor.build_var2val(
                info,
                project_info)

            logger.debug(f'adding task to queue:{info['ASSR']}')
            self._add_task(
                project_info['name'],
                info['SUBJECT'],
                info['SESSION'],
                info['ASSR'],
                json.dumps(info['INPUTS']),
                inputlist,
                var2val,
                processor.walltime_str,
                processor.memreq_mb,
                processor.yaml_file,
                processor.user_inputs,
                processor.proctype,
                processor.procversion,
                custom=custom
            )

            # Set new statuses to be updated
            new_proc_status = JOB_RUNNING
            new_qc_status = JOB_PENDING
        except NeedInputsException as e:
            new_proc_status = NEED_INPUTS
            new_qc_status = e.value
        except NoDataException as e:
            new_proc_status = NO_DATA
            new_qc_status = e.value
        except Exception as err:
            raise Exception(f'add task failed:{err}')

        info['xsitype'] = processor.xsitype

        # Update in database
        if new_proc_status != old_proc_status:
            self._update_assessor_procstatus(info, new_proc_status)
            info['PROCSTATUS'] = new_proc_status

        if new_qc_status != old_qc_status:
            self._update_assessor_qcstatus(info, new_qc_status)
            info['QCSTATUS'] = new_qc_status

        return info

    def get_session_assessor(self, project_info, session, processor, inputs):
        assessor = None
        project = project_info['name']

        # Try to match with existing
        assrs = project_info['assessors'].copy()
        assrs = [x for x in assrs if x['SESSION'] == session]
        assrs = [x for x in assrs if x['PROCTYPE'] == processor.proctype]
        for a in assrs:
            try:
                if self._compare_inputs(inputs, a['INPUTS']):
                    assessor = a
                    break
            except Exception as err:
                logger.debug('compare failed', err)
                continue

        if assessor:
            logger.debug('matches existing:{}'.format(assessor['ASSR']))
            return assessor
        elif self._create_enabled:
            logger.debug('no existing assessors found, creating a new one')

            # Create the assessor
            subject = self._subject_for_session(project_info, session)
            proctype = processor.proctype
            logger.debug(f'no match, creating session assessor:{subject=}:{session=}:{proctype=}:{inputs=}')

            if self._archive == 'xnat':
                _, assessor = processor.create_assessor_pd(
                    project,
                    subject,
                    session,
                    inputs
                )
            else:
                assessor = processor.create_assessor(
                    self._rootdir,
                    project,
                    subject,
                    session,
                    inputs
                )
                logger.debug(f'got assessor:{assessor["ASSR"]}')

            # Add to currently loaded data with full_path set
            assr = assessor['ASSR']
            if self._archive == 'xnat':
                assessor['full_path'] = f'/projects/{project}/subjects/{subject}/experiments/{session}/assessors/{assr}'
            else:   
                assessor['full_path'] = f'projects/{project}/ASSESSORS/{subject}/{assr}'

            project_info['assessors'].append(assessor)
            logger.debug('created:{}'.format(assessor['ASSR']))
            return assessor
        else:
            return None


    def _subject_for_session(self, project_info, session):       
        # Get the subject for this session
        scans = [x for x in project_info['scans'] if x['SESSION'] == session]
        subject = scans[0]['SUBJECT']
        return subject


    def _compare_inputs(self, inputs1, inputs2):
        assert type(inputs1) == dict
        assert type(inputs2) == dict
        return inputs1 == inputs2

    def _update_assessor_procstatus(self, info, procstatus):
        # set on xnat or in tsv files
        if self._archive == 'xnat':
            projectinfo.update_procstatus_xnat(info, procstatus)
        else:
            projectinfo.update_procstatus_localdir(self._rootdir, info, procstatus)

    def _update_assessor_qcstatus(self, info, qcstatus):
        # set on xnat or in tsv files
        if self._archive == 'xnat':
            projectinfo.update_qcstatus_xnat(info, qcstatus)
        else:
            projectinfo.update_qcstatus_localdir(self._rootdir, info, qcstatus)

    def _set_task(self, task):
        self._db.set_task(task)

    def _add_task(
        self,
        project,
        subject,
        session,
        assr,
        inputs,
        inputlist,
        var2val,
        walltime,
        memreq,
        yamlfile,
        userinputs,
        proctype,
        procversion,
        custom=False
    ):
        """Create or update task record"""

        # Convert to string for storing
        var2val = json.dumps(var2val)
        inputlist = json.dumps(inputlist)
        userinputs = json.dumps(userinputs)


        try:
            self._set_task({
                'ASSR': assr,
                'PROCTYPE': proctype,
                'INPUTS': inputs,
                'PROJECT': project,
                'SUBJECT': subject,
                'SESSION': session,
                'PROCVERSION': procversion,
                'PROCSTATUS': 'QUEUED',
                'INPUTLIST': inputlist,
                'VAR2VAL': var2val,
                'TIMEREQ': walltime,
                'MEMREQ': memreq,
                'YAMLFILE': yamlfile,
                'USERINPUTS': userinputs,
                'TIMEUSED': '',
                'MEMUSED': ''
            })
        except Exception as err:
            raise Exception(f'set task failed:{err}')
