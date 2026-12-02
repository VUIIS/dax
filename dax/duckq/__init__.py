'''Task Queue database in .duckdb file'''

# To use with XNAT, set archive to xnat in setings/main.yaml.

# To use without XNAT, set archive to localdir in settings/main.yaml 
# (or exclude setting to use default of localdir)

# When using XNAT, scans and assessors are read from XNAT for building.
# New assessors are created on XNAT by the processor. The qcstatus and 
# procstatus are updated when the assessor builds. These XNAT statuses
# are not updated again while job is running.
# The XNAT assessor is completed by dax upload.

# When using localdir, scans and assessors are read from .tsv files.
# New assessors are created by appending to the file (processor_localdir.py).
# The qcstatus and procstatus are updated in the file when the assessor builds.
# Similar to XNAT, these statuses are not updated while the job is running.
# The localdir assessor is completed by duckq.tasklauncher, dax upload
# is not required.

# For both XNAT and localdir, the processors are on disk 
# in settings/processors.yaml
