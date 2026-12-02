import sys

from dax.duckq.projectinfo import load_xnat


if __name__ == '__main__':
    project = sys.argv[1]

    info = load_xnat(project)

    for k, v in info.items():
        if isinstance(v, list):
            print(f'{k}:n={len(v)}')
        else:
            print(f'{k}:{v}')

    print('DONE!')
