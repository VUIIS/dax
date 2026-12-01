import os

from dax.duckq.taskbuilder import TaskBuilder
from dax.duckq.taskdatabase import TaskDatabase
from dax.duckq.tasklauncher import TaskLauncher


def run(
    xnat,
    processors_dir,
    db_file,
    yamlfile=None,
    projects=None,
    run_create=True,
    run_build=True,
    run_launch=True,
    run_update=True,
):
    #opt_processors = f'{rootdir}/processors.yaml'
    #opt_launcher = f'{rootdir}/launcher.yaml'
    builder = None
    launcher = None
    only_projects = None

    if projects:
        only_projects = projects.split(',') or None

    # Create a task launcher
    launcher = TaskLauncher(xnat, rootdir)

    # Task builder
    builder = TaskBuilder(rootdir)

    # Database
    db = TaskDatabase(db_file)

    # Load optional launcher settings from file
    if os.path.isfile(opt_launcher):
        launcher.apply_settings(opt_launcher)

    # Configure as requested
    if not run_launch:
        launcher.disable_launch()

    if not run_build:
        builder.disable_build()

    if not run_create:
        builder.disable_create()

    if not run_update:
        launcher.disable_update()

    # Set processors from command-line or default optional location
    if yamlfile:
        builder.set_processors(yamlfile)
    elif os.path.isfile(opt_processors):
        builder.set_processors(opt_processors)

    if run_build or run_create:
        builder.update_all(only_projects=only_projects)

    if run_launch or run_update:
        launcher.update(projects=only_projects)
