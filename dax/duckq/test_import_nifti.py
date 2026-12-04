import os, sys

from dax.duckq import projectinfo


if __name__ == '__main__':
    rootdir = os.environ['DAXROOTDIR']
    src = sys.argv[1]
    dst = sys.argv[2]

    project, subject, session, scanid, scantype = split(dst, '/')

    descrip = scantype

    projectinfo.import_nifti_localdir(rootdir, project, subject, session, scanid, scantype, descrip, src)
