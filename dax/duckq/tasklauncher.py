"""DAX launcher with job queue in .duckdb"""

import os
import logging
import json
import subprocess
from datetime import date
import shutil
import time
import traceback
import yaml

import pandas as pd

from ..cluster import PBS, cj_subcmd, DAX_SETTINGS, command_found
from ..lockfiles import lock_flagfile, unlock_flagfile
from .taskqueue import TaskQueue
from . import projectinfo
from .processors_localdir import load_from_yaml as load_from_yaml_localdir
from ..processors import load_from_yaml as load_from_yaml_xnat
from ..XnatUtils import get_interface


logger = logging.getLogger('dax')


DONE_STATUSES = [
    'COMPLETE',
    'JOB_FAILED',
    'LOST'
]

SUBDIRS = ['OUTLOG', 'PBS', 'PROCESSOR', 'DAX']

COMPLETED_STATUSES = [
    'COMPLETED',
    'FAILED',
    'CANCELLED',
    'NODE_FAIL',
    'OUT_OF_MEMORY',
    'TIMEOUT'
]


class TaskLauncher(object):
    # Launches tasks on cluster and tracks updates

    def __init__(self, rootdir, qlimit=10, plimit=10, perlimit=25, launch_enabled=True, update_enabled=True, finish_enabled=True):
        self._rootdir = rootdir
        self._archive = 'localdir' # or xnat
        self._dbfile = f'{rootdir}/db/dax.duckdb'
        self._singularitys_dir = f'{rootdir}/singularitys'
        self._yamldir = f'{rootdir}/processors'
        self._flags_dir = f'{rootdir}/flagfiles'
        self._templates_dir = f'{rootdir}/templates'
        self._perlimit = perlimit
        self._qlimit = qlimit
        self._plimit = plimit
        self._launch_enabled = launch_enabled
        self._update_enabled = update_enabled
        self._finish_enabled = finish_enabled
        self._pperlimit = None
        self.load_main_settings(f'{rootdir}/settings/main.yaml')
        self._db = TaskQueue(self._dbfile)

        if self._archive == 'xnat':
            with get_interface() as xnat:
                self._xnat_host = xnat.host
                self._xnat_user = xnat.user
        else:
            self._xnat_host = 'localdir'
            self._xnat_user = 'localdir'

    def load_main_settings(self, filename):
        # Load settings from yaml file
        with open(filename, 'r', encoding='utf-8') as f:
            data = yaml.safe_load(f)

        if 'singularitys_dir' in data:
            self._singularitys_dir = data['singularitys_dir']

        if 'yaml_dir' in data:
            self._yamldir = data['yaml_dir']

        if 'flags_dir' in data:
            self._flags_dir = data['flags_dir']

        if 'templates_dir' in data:
            self._templates_dir = data['templates_dir']

        if 'qlimit' in data:
            self._qlimit = int(data['qlimit'])

        if 'plimit' in data:
            self._plimit = int(data['plimit'])

        if 'perlimit' in data:
            self._perlimit = int(data['perlimit'])

        if 'pperlimit' in data:
            self._pperlimit = data['pperlimit']

    def _set_qlimit(self, qlimit):
        try:
            self._qlimit = int(qlimit)
        except Exception as err:
            logger.error(f'failed to set qlimit:{qlimit}:{err}')

    def _set_plimit(self, plimit):
        try:
            self._plimit = int(plimit)
        except Exception as err:
            logger.error(f'failed to set plimit:{plimit}:{err}')

    def _set_perlimit(self, perlimit):
        try:
            self._perlimit = int(perlimit)
        except Exception as err:
            logger.error(f'failed to set perlimit:{perlimit}:{err}')

    def _load_queue(self, projects=None):
        logger.debug('loading current taskqueue records')
        records = self._db.load_taskqueue().to_dict('records')

        if projects:
            records = [x for x in records if x['PROJECT'] in projects]

        # Ignore deleted
        records = [x for x in records if x['PROCSTATUS'] != 'DELETEME']

        return records

    def _update_running(self, projects=None):
        """Update running jobs and apply to db"""
        updates = []

        records = self._load_queue(projects=projects)
        logger.info(f'{len(records)} total in taskqueue')

        running_list = [x for x in records if x['PROCSTATUS'] == 'RUNNING']

        if not running_list:
            logger.debug('no running tasks to update')
            return

        logger.info(f'{len(running_list)} running tasks to update')
        logger.debug(running_list)

        # Update each task
        c = 0
        for i, t in enumerate(running_list):
            # check on running job
            assr = t['ASSR']
            logger.debug(f'checking on running job:{assr}')
            task_updates = get_running_updates(t)
            if task_updates:
                # Set primeary key then add to batch updates
                task_updates['ASSR'] = assr
                logger.debug(f'task updates:{task_updates}')
                updates.append(task_updates)
                c+=1

        if updates:
            # apply changes
            logger.debug(f'updating database:{updates}')
            try:
                self._apply_updates_task(updates)
                logger.info(f'{c} tasks with changes updated successfully')
            except Exception as err:
                logger.error(f'error while applying task updates:{err}')

    def _update_completed(self, projects=None):
        """Update completed jobs and apply to db"""
        records = self._load_queue(projects=projects)
        updates = []
        completed_list = [x for x in records if x['PROCSTATUS'] in COMPLETED_STATUSES]

        if not completed_list:
            logger.info('no completed tasks to update')
            return

        logger.info(f'{len(completed_list)} tasks ready to complete')
        logger.debug(completed_list)

        # completed jobs
        c = 0
        for i, t in enumerate(completed_list):
            assr = t['ASSR']
            try:
                logger.debug(f'completing task:{assr}')
                status = self._complete_task(t)
                c+=1
                logger.info(f'{c}:{assr}:task completed successfully:{status=}')
            except FileNotFoundError as err:
                logger.error(f'failed to complete, skipping:{assr}:{err}')
                continue

            # Add final status to updates
            updates.append({'ASSR': assr, 'PROCSTATUS': status})

        logger.info(f'{c} tasks completed successfully')

        if updates:
            # apply changes
            logger.debug(f'updating database:{updates}')
            try:
                self._apply_updates_task(updates)
            except Exception as err:
                logger.error(f'error while applying task updates:{err}')

    def _archive_done(self, projects=None):
        """Move done tasks (complete or job_failed) to assessors"""
        updates = []
        records = self._load_queue(projects=projects)
        done_list = [x for x in records if x['PROCSTATUS'] in DONE_STATUSES]

        if not done_list:
            logger.info('no tasks ready to archive')
            return

        logger.info(f'{len(done_list)} tasks ready to archive')
        logger.debug(done_list)

        # Finish done tasks
        c = 0
        for i, t in enumerate(done_list):
            assr = t['ASSR']
            try:
                logger.debug(f'archiving task:{assr}')
                self._archive_task(t)
                c+=1
                logger.info(f'{c}:{assr}:archived successfully')
            except Exception as err:
                logger.error(f'failed to archive, skipping:{assr}:{err}')
                continue

        logger.info(f'{c} tasks archived successfully')

    def _archive_task(self, task):
        proj = task['PROJECT']
        assr = task['ASSR']

        # Copy results from taskqueue record to assessor record
        try:
            updates = {
                'PROCSTATUS': task['PROCSTATUS'],
                'QCSTATUS': 'Needs QA',
                'JOBNODE': task['JOBNODE'],
                'JOBSTARTTIME': task['JOBSTARTTIME'],
                'JOBENDTIME': task['JOBENDTIME'],
                'TIMEREQ': task['TIMEREQ'],
                'MEMREQ': task['MEMREQ'],
                'TIMEUSED': task['TIMEUSED'],
                'MEMUSED': task['MEMUSED'],
                'YAMLFILE': task['YAMLFILE'],
                'USERINPUTS': task['USERINPUTS']
            }
            projectinfo.update_assessor_localdir(
                self._rootdir,
                proj,
                assr, 
                updates
            )
        except Exception as err:
            logger.error(f'failed to apply task updates to assessor:{assr}:{err}')
            return

        try:
            # Set record in taskqueue to DELETEME?
            self._apply_updates_task([{
                'ASSR': assr,
                'PROCSTATUS': 'DELETEME'
            }])
        except Exception as err:
            logger.error(f'failed to archive task:{assr}:{err}')
            return

    def _launch(self, projects=None):
        q_limit = self._qlimit
        p_limit = self._plimit
        updates = []
        launch_list = []
        running_list = []

        # Load lists of tasks currently running and ready to launch
        records = self._load_queue(projects=projects)
        running_list = [x for x in records if x['PROCSTATUS'] == 'RUNNING']
        launch_list = [x for x in records if x['PROCSTATUS'] == 'QUEUED']

        if launch_list and (self._perlimit or self._pperlimit):
            # Apply proc/proj limits, filter out proc/proj over limits
            logger.info(f'applying proc/proj limits to launch list:n={len(launch_list)}')
            launch_list = self._apply_perlimit(launch_list, running_list)

        if not launch_list:
            logger.info('no tasks ready to launch')
            return

        logger.info(f'{len(launch_list)} tasks ready to launch')

        # Launch jobs
        c = 0
        for i, t in enumerate(launch_list):
            assr = t['ASSR']
            outdir = self._task_dir(t)

            launched, pending = count_jobs()
            logger.debug(f'Cluster:{launched}/{q_limit} total, {pending}/{p_limit} pending')

            if launched >= q_limit:
                logger.info(f'queue limit reached:{q_limit}')
                break

            if pending >= p_limit:
                logger.info(f'pending limit reached:{p_limit}')
                break

            if os.path.exists(outdir):
                logger.info(f'cannot launch, found existing dir:{outdir}')
                updates.append({
                    'ASSR': assr,
                    'PROCSTATUS': 'EXISTING',
                })
                continue

            try:
                logger.debug(f'launch:{i}:{assr}')

                make_task_dirs(outdir)

                # Copy from local
                src = os.path.join(self._yamldir, t['YAMLFILE'])
                dst = os.path.join(
                    f'{outdir}/PROCESSOR',
                    os.path.basename(t['YAMLFILE'])
                )
                shutil.copyfile(src, dst)
                t['YAMLFILE'] = dst
                t['outdir'] = outdir

                # Launch it!
                jobid = self.launch_task(t)
                if not jobid:
                    raise Exception('launch failed')

                # Increment launch counter
                c+=1

                logger.info(f'{c}:{assr}:launched successfully:{jobid=}')

                updates.append({
                    'ASSR': assr,
                    'PROCSTATUS': 'RUNNING',
                    'JOBID': jobid,
                })

            except Exception as err:
                logger.error(err)
                traceback.print_exc()
                updates.append({
                    'ASSR': assr,
                    'PROCSTATUS': 'LAUNCH_FAILED',
                })
                logger.debug(f'delete_task_dirs:{outdir}')
                delete_task_dirs(outdir)

        if c > 0:
            logger.info(f'{c}:tasks launched successfully')

        if updates:
            # upload changes
            logger.debug(f'updating database:{updates}')
            try:
                self._apply_updates_task(updates)
            except Exception as err:
                logger.error(f'error while applying updates:{err}')

    def _apply_updates_task(self, updates):
        logger.debug(f'applying task updates to db:{updates}')
        self._db.update_tasks(updates)

    def update(self, projects=None):
        """Update all tasks in taskqueue"""

        # Try to lock
        os.makedirs(self._flags_dir, exist_ok=True)
        lock_file = f'{self._flags_dir}/rcq.pid'
        success = lock_flagfile(lock_file)
        if not success:
            # Failed to get lock
            logger.error('failed to get lock:{}'.format(lock_file))
            return

        try:
            if self._update_enabled:
                # Update currently running
                self._update_running(projects=projects)

                # Update completed
                self._update_completed(projects=projects)

            # Launch
            if self._launch_enabled:
                self._launch(projects=projects)

            if self._finish_enabled:
                # Archive finished tasks
                self._archive_done(projects=projects)

            logger.info('tasklauncher.update:DONE!')

        finally:
            # Delete the lock file
            logger.debug(f'deleting lock file:{lock_file}')
            unlock_flagfile(lock_file)

    def _apply_perlimit(self, launch_list, running_list):
        result_list = []
        per_limit = int(self._perlimit)
        pper_limit = self._pperlimit
        running_counts = {}

        # Get the proj/proc tuples from launch list, count existing, count new, apply
        if len(running_list) > 0:
            df = pd.DataFrame(running_list)
            df['PROCTYPE'] = df['ASSR'].str.rsplit('-x-', n=2).str[1]
            running_counts = df.groupby(['PROJECT', 'PROCTYPE']).size().to_dict()

        for x in launch_list:
            proctype = x['ASSR'].rsplit('-x-', 2)[1]
            project = x['PROJECT']

            if (project, proctype) not in running_counts:
                # Initialize proj/type with nothing yet running
                running_counts[(project, proctype)] = 0

            if running_counts[(project, proctype)] >= per_limit:
                logger.debug(f'cannot launch, too many already running:{project}:{proctype}')
                continue

            print(pper_limit)
            print(proctype)
            print(int(pper_limit[proctype]))
            if proctype in pper_limit and running_counts[(project, proctype)] >= int(pper_limit[proctype]):
                # Apply proctype specific limit
                logger.debug(f'cannot launch, too many already running pperlimit:{project}:{proctype}')
                continue

            # Append to list and increment counter for proj/type
            logger.debug(f'appending to launch list:{project}:{proctype}')
            result_list.append(x)
            running_counts[(project, proctype)] += 1

        return result_list

    def create_complete_flag(self, task):
        _filename = f'{self._task_dir(task)}/READY_TO_COMPLETE.txt'
        open(_filename, 'w').close()

    def create_failed_flag(self, task):
        _filename = f'{self._task_dir(task)}/JOB_FAILED.txt'
        open(_filename, 'w').close()

    def has_ready_flag(self, task):
        _filename = f'{self._task_dir(task)}/READY_TO_UPLOAD.txt'
        return os.path.exists(_filename)

    def has_failed_flag(self, task):
        _filename = f'{self._task_dir(task)}/JOB_FAILED.txt'
        return os.path.exists(_filename)

    def _load_processor(self, yaml_file, user_inputs, job_template):
        processor = None
        imagedir = self._singularitys_dir

        # Load the processor
        if self._archive == 'xnat':
            processor = load_from_yaml_xnat(
                yaml_file,
                user_inputs=user_inputs,
                job_template=job_template,
                singularity_imagedir=imagedir,
            )
        else:
            processor = load_from_yaml_localdir(
                yaml_file,
                user_inputs=user_inputs,
                job_template=job_template,
                singularity_imagedir=imagedir,
            )

        return processor

    def launch_task(self, task):
        """Launch task as SLURM Job, write batch and submit. Return job id."""
        assr = task['ASSR']
        outdir = task['outdir']
        walltime = task['TIMEREQ']
        memreq = task['MEMREQ']
        inputlist = json.loads(task['INPUTLIST'], strict=False)
        var2val = json.loads(task['VAR2VAL'].replace('\\\\', '\\'), strict=False)
        yaml_file = task['YAMLFILE']
        user_inputs = json.loads(task['USERINPUTS'] or 'null', strict=False)
        job_template = f'{self._templates_dir}/job_template_localdir.txt'
        batch_file = f'{outdir}/PBS/{assr}.slurm'
        outlog = f'{outdir}/OUTLOG/{assr}.txt'
        jobdir = f'/tmp/{assr}'
        spec_file = f'{outdir}/PROCESSOR/{assr}.txt'

        processor = self._load_processor(
            yaml_file,
            user_inputs,
            job_template
        )

        # Build the command text
        cmds = processor.build_text(
            var2val,
            inputlist,
            jobdir,
            outdir,
            self._xnat_host,
            self._xnat_user)

        # Write the script
        logger.debug(f'writing batch file:{batch_file}')
        batch = PBS(
            batch_file,
            outlog,
            [cmds],
            walltime,
            mem_mb=memreq,
            ppn=1,
            env=None,
            email=None,
            email_options='FAIL',
            job_template=job_template,
            xnat_host=self._xnat_host
        )

        # Save to file
        batch.write()

        # Write the processor spec file to be used for info on pdf
        processor.write_processor_spec(spec_file)

        # Submit the saved file
        if not command_found('squeue'):
            raise Exception('squeue command not found')

        jobid, job_failed = batch.submit(outlog=outlog)
        success = not job_failed
        logger.debug(f'job submit results:{assr}:{jobid=}:{success=}')

        return jobid

    def task_to_diskq(self, task):
        # Move to diskq for dax upload to handle from here
        resdir = f'{self._rootdir}/Spider_Upload_Dir'
        diskq = f'{resdir}/DISKQ'
        assr = task['ASSR']
        today_str = str(date.today())

        # Check for failed job
        if not self.has_ready_flag(task):

            # Create failed flag
            if not self.has_failed_flag(task):
                self.create_failed_flag(task)

            # Set task status to be saved as failed
            task['PROCSTATUS'] = 'JOB_FAILED'

        # Save attributes to disk
        save_attr(f'{diskq}/jobstartdate/{assr}', today_str)
        save_attr(f'{diskq}/jobid/{assr}', task['JOBID'])
        save_attr(f'{diskq}/memused/{assr}', task['MEMUSED'])
        save_attr(f'{diskq}/walltimeused/{assr}', task['TIMEUSED'])
        save_attr(f'{diskq}/jobnode/{assr}', task['JOBNODE'])

        if task['PROCSTATUS'] in ['COMPLETED', 'COMPLETE']:
            save_attr(f'{diskq}/procstatus/{assr}', 'COMPLETE')
        else:
            save_attr(f'{diskq}/procstatus/{assr}', 'JOB_FAILED')

        # Copy batch file to diskq so upload works correctly
        try:
            os.makedirs(f'{diskq}/BATCH')
        except FileExistsError:
            pass
        shutil.copyfile(
            f'{resdir}/{assr}/PBS/{assr}.slurm',
            f'{diskq}/BATCH/{assr}.slurm'
        )

        # Copy processor files for info on pdf
        try:
            os.makedirs(f'{diskq}/processor')
        except FileExistsError:
            pass

        shutil.copy(
            task['YAMLFILE'],
            f'{diskq}/processor'
        )
        shutil.copyfile(
            f'{resdir}/{assr}/PROCESSOR/{assr}.txt',
            f'{diskq}/processor/{assr}'
        )

        # Finally, Set ready to complete flag to trigger upload
        self.create_complete_flag(task)

    def _complete_task(self, task):
        """Complete task"""
        today_str = str(date.today())
        status = 'COMPLETE'

        # Check for failed job
        if not self.has_ready_flag(task):

            # Create failed flag
            if not self.has_failed_flag(task):
                self.create_failed_flag(task)

            # Set task status to be saved as failed
            status = 'JOB_FAILED'
        else:
            status = 'COMPLETE'

        # Finally, complete flag
        self.create_complete_flag(task)

        # Save attributes to disk
        logger.debug(f'saving task results file')
        task['PROCSTATUS'] = status
        self._save_results(task)

        return status

    def _save_results(self, task):
        filename = f'{self._task_dir(task)}/dax.txt'

        logger.debug(f'save task results:{filename}')
        with open(filename, 'w') as f:
            for k in sorted(task.keys()):
                v = str(task[k])
                f.write(f'{k}={v}\n')

    def disable_launch(self):
        self._launch_enabled = False

    def disable_finish(self):
        self._finish_enabled = False

    def disable_update(self):
        self._update_enabled = False

    def _task_dir(self, task):
        assr = task['ASSR']
        proj = task['PROJECT']
        subj = assr.split('-x-')[1]

        if self._archive == 'xnat':
            return f'{self._rootdir}/Spider_Upload_Dir/{assr}'
        else:
            return f'{self._rootdir}/projects/{proj}/ASSESSORS/{subj}/{assr}'

def get_running_updates(task):
    """Update information about given task from local SLURM."""
    assr = task['ASSR']
    task_updates = {}

    if not task.get('JOBID', ''):
        logger.info(f'no jobid for task:{assr}')
        return {}

    jobid = task['JOBID']
    cmd = f'sacct -j {jobid}.batch --units G --noheader -p --format MaxRss,cputime,NodeList,Start,End,State'

    logger.debug(f'running command:{cmd}')

    try:
        output = subprocess.check_output(cmd, shell=True)
        output = output.decode().strip()
    except subprocess.CalledProcessError:
        logger.info(f'error running command:{cmd}')
        return

    if not output:
        logger.debug(f'no output')
        return

    logger.debug(output)

    job_mem,job_time,job_node,job_start,job_end,job_state,_ = output.split('|')

    # only update usage if job is not still running
    if job_state == 'RUNNING':
        logger.debug(f'job still running, not checking time/mem usage yet:{assr}')
    else:
        if job_mem and job_mem != task.get('MEMUSED', ''):
            task_updates['MEMUSED'] = job_mem

        if job_time and job_time != task.get('TIMEUSED', ''):
            task_updates['TIMEUSED'] = job_time

    if job_node and job_node != task.get('JOBNODE', ''):
        task_updates['JOBNODE'] = job_node

    if job_start and job_start != task.get('JOBSTARTTIME', ''):
        task_updates['JOBSTARTTIME'] = job_start

    if job_end and job_end != 'Unknown' and job_end != task.get('task_jobend', ''):
        task_updates['JOBENDTIME'] = job_end

    if job_state != task['PROCSTATUS']:
        logger.debug(f'changing status to:{job_state}')
        task_updates['PROCSTATUS'] = job_state

    return task_updates


def count_jobs():
    """
    Count the number of jobs in the queue on the cluster
    :return: number of jobs in the queue as tuple of (launched, pending)
    """
    if not command_found('squeue'):
        raise Exception('cannot count jobs, squeue command not found')    

    try:
        launched = cj_subcmd(DAX_SETTINGS.get_cmd_count_jobs_launched())
        pending = cj_subcmd(DAX_SETTINGS.get_cmd_count_jobs_pending())
        logger.debug(f'{launched=}, {pending=}')
    except Exception as err:
        raise 'failed to count jobs:{err}'
 
    return (launched, pending)


def make_task_dirs(taskdir):
    """Make subdirectories for task directory."""
    for subdir in SUBDIRS:
        try:
            os.makedirs(os.path.join(taskdir, subdir))
        except FileExistsError:
            pass


def delete_task_dirs(taskdir):
    """Remove task directory."""
    try:
        shutil.rmtree(taskdir)
    except Exception as err:
        logger.error(f'while deleting:{taskdir}')
