import os

from dax.duckq.taskbuilder import TaskBuilder
from dax.duckq.taskdatabase import TaskDatabase
from dax.duckq.tasklauncher import TaskLauncher
from dax.duckq.analysislauncher import AnalysisLauncher


def run(
    rootdir,
    projects=None,
    run_create=True,
    run_build=True,
    run_launch=True,
    run_update=True,
    run_finish=True
):
    builder = None
    launcher = None
    only_projects = None

    if projects:
        only_projects = projects.split(',') or None

    # Create a task launcher
    launcher = TaskLauncher(rootdir)

    # Task builder
    builder = TaskBuilder(rootdir)

    # Configure as requested
    if not run_launch:
        launcher.disable_launch()

    if not run_build:
        builder.disable_build()

    if not run_create:
        builder.disable_create()

    if not run_update:
        launcher.disable_update()

    if not run_finish:
        launcher.disable_finish()

    if run_build or run_create:
        builder.update_all(only_projects=only_projects)

    if run_launch or run_update:
        launcher.update(projects=only_projects)

    # Handle analyses
    analyses = AnalysisLauncher(rootdir)
    analyses.update(
        projects=projects,
        launch_enabled=run_launch,
        update_enabled=run_update,
    )
