# When using localdir, scans and assessors are read from .tsv files.
# New assessors are created by appending to the file (processor_localdir.py).
# The qcstatus and procstatus are updated in the file when the assessor builds.
# Similar to XNAT, these statuses are not updated while the job is running.
# The localdir assessor is completed by duckq.tasklauncher, dax upload
# is not required.
