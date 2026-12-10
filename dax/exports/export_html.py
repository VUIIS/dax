# exporter function:
#
# inputs: 
#    -project info, table of scans, assessors, sgp
# outputs: 
#   -html file


import logging
from datetime import datetime
from pathlib import Path
import json
from importlib import resources

import pandas as pd
import numpy as np

from .export_templates import *


logger = logging.getLogger('dax')


STATS_COLUMNS = [
    'ASSR', 'PROJECT', 'SUBJECT', 'SESSION', 'SESSTYPE', 'SITE', 'DATE', 'PROCTYPE'
]

ANALYSES_COLUMNS = [
    'PROJECT', 'ID', 'NAME', 'STATUS', 'REPORT', 'BATCH',
    'LOGFILE', 'COVARS', 'OUTPUT', 'PROCESSOR', 'SUBJECTS', 'NOTE'
]

PROCESSORS_COLUMNS = [
    'ID', 'PROJECT', 'TYPE', 'FILTER', 'ARGS'
]


def save(data, filename, projects=None, tabs=None, emojis=False):
    print(f'save:{filename}')
    if projects:
        for k in data.keys():
            logger.info(f'save:filtering:{t}:{projects}')
            #data[t] = [x for x in data[t] if x['PROJECT'] in projects]
            data[t] = data[t][data[t].PROJECT.isin(projects)]

    if tabs:
        tabs = tabs.replace(' ', '').split(',')
    else:
        tabs = ['qa', 'stats', 'processors', 'analyses', 'taskqueue']

    print(f'tabs to save:{tabs}')

    print(data.keys())

    if emojis:
        # Set emoji statuses on scans/assessors
        logger.info('_set_emojis')
        _set_emojis(data)
    else:
        logger.info('_set_statuses')
        _set_statuses(data)

    logger.info('set timestamp')
    data['timestamp'] = datetime.now().strftime("%I:%M:%S %p %Y-%m-%d ")

    if 'qa' in tabs:
        logger.info('qa tab')
        data['qa'] = pd.concat([data['scans'], data['assessors']]).fillna(np.nan)

        if 'DATE' not in data['qa']:
            data['qa']['DATE'] = ''

        data['qa'].DATE = pd.to_datetime(data['qa'].DATE).dt.date

        # Merge in subject columns
        print(data['subjects'])
        data['qa'] = pd.merge(
            data['qa'],
            data['subjects'],
           left_on=('SUBJECT','PROJECT'),
            right_on=('ID','PROJECT'),
            how='left'
        ).drop(columns=['ID'])


        # Get map of projects to proc types
        data['proj2proctypes'] = _map_proj2proctypes(data['qa'])

        # Get map of projects to sess types
        data['proj2sesstypes'] = _map_proj2sesstypes(data['qa'])

        # Get map of projects to scan types
        data['proj2scantypes'] = _map_proj2scantypes(data['qa'])

    if 'stats' in tabs:
        logger.info('stats tab')

        # Merge in stats columns
        data['stats'] = pd.merge(
            data['stats'],
            data['subjects'],
            left_on=('SUBJECT','PROJECT'),
            right_on=('ID', 'PROJECT'),
            how='left'
        ).drop(columns=['ID'])

        data['stats'] = data['stats'].replace('', np.nan).dropna(subset=['SESSTYPE'])
        data['stats'] = data['stats'].replace(r'^\s*$', np.nan, regex=True).replace(np.nan, '')
        data['stats'].DATE = pd.to_datetime(data['stats'].DATE).dt.date

        # Add processing type to list stats mapping
        data['proc2stats'] = _map_proc2stats(data['stats'])


    logger.info('to_html')

    # Get html from ag grid data
    html_text = _to_html(data, only_tabs=tabs)

    # Write html to file
    logger.info(f'saving html:{filename}')
    _write_html(html_text, filename)


def _map_proc2stats(stats):
    proc2stats = {}

    for proc in stats.PROCTYPE.unique():
        # Get columns with values for this proctype, no blanks
        df = stats[stats.PROCTYPE == proc]
        df = df.replace(r'^\s*$', np.nan, regex=True)
        df = df.dropna(axis=1, how='all')
        proc2stats[proc] = [x for x in list(df.columns) if x not in STATS_COLUMNS]

    return proc2stats


def _map_proj2proctypes(qa):
    proj2types = {}

    for proj in qa.PROJECT.unique():
        # Get columns with values for this project
        _types = qa[qa.PROJECT == proj].PROCTYPE.unique()
        proj2types[proj] = sorted(list([str(x) for x in _types if str(x)]))

    return proj2types


def _map_proj2sesstypes(qa):
    proj2types = {}

    for proj in qa.PROJECT.unique():
        # Get columns with values for this project
        _types = qa[qa.PROJECT == proj].SESSTYPE.unique()
        proj2types[proj] = sorted(list([str(x) for x in _types if str(x)]))

    return proj2types


def _map_proj2scantypes(qa):
    proj2types = {}

    for proj in qa.PROJECT.unique():
        # Get columns with values for this project
        df = qa[qa.PROJECT == proj]
        proj2types[proj] = list(df.SCANTYPE.unique())

    return proj2types

def _set_statuses(data):
    # scan status
    df = data['scans']
    if 'QCSTATUS' in df:
        df['STATUS'] = df['QCSTATUS'].fillna('UNKNOWN')
    elif 'QUALITY' in df:
        df['STATUS'] = df['QUALITY'].fillna('UNKNOWN')
    else:
        df['STATUS'] = 'UNKNOWN'

    # assessor status as single emoji
    df = data['assessors']

    # Handle a few specific procstatuses
    if 'PROCSTATUS' in df:
        df['STATUS'] = df['PROCSTATUS'].map({
            'NEED_INPUTS': 'NEED_INPUTS',
            'JOB_FAILED': 'JOB_FAILED',
        })

    # Otherwise use QCSTATUS
    if 'QCSTATUS' in df:
        df['STATUS'] = df['QCSTATUS'].map({
            'Passed': 'Passed',
            'Job Pending': 'Job Running',
            'Needs QA': 'Needs QA',
            'Failed': 'Failed QA',
        }).fillna('UNKNOWN')


def _set_emojis(data):
# set a single emoji status for assessors and scans
# scans maps from quality, assessors from PROCSTATUS/QCSTATUS

#  'COMPLETE,Failed': '',
#  'COMPLETE,NeedsEdits': '',
#  'COMPLETE,NeedsQA': '',
#  'COMPLETE,Passed': '',
#  'JOB_FAILED,LaunchFailed': '',
#  'JOB_RUNNING,JobPending': '',
#  'JOB_RUNNING,JobRunning': '',
#  'NEED_INPUTS,JobPending': '',
#  'NEED_INPUTS,NeedAssr': '',
#  'COMPLETE,NeedsEdits': '',
#  'NEED_INPUTS,No Resource': '',
#  'NEED_INPUTS,No Files': '',
#  'NEED_INPUTS,xxxxxxxxxxxxx': '',

    # scan status as single emoji
    df = data['scans']
    df['STATUS'] = df['QUALITY'].map({
        'usable': '✅',
        'unusable': '❌',
        'questionable': '🟡',
    }).fillna('?')

    # assessor status as single emoji
    df = data['assessors']

    # Handle a few specific procstatuses
    df['STATUS'] = df['PROCSTATUS'].map({
        'NEED_INPUTS': '🟡',
        'JOB_FAILED': '🟡',
    })

    # Otherwise use QCSTATUS
    df['STATUS'] = df['QCSTATUS'].map({
        'Passed': '✅',
        'Job Pending': '🔷',
        'Needs QA': '🟩',
        'Failed': '❌',
    }).fillna('?')


def _to_html(data, only_tabs=None):
    html_text = ''
    tabs = []

    if only_tabs:
        include_tabs = only_tabs
    else:
        include_tabs = ['qa', 'stats', 'processors', 'analyses', 'taskqueue']

    if 'qa' in include_tabs:
        tabs.append({'label': 'qa', 'panel': _qa_panel(data),  'active': True})

    if 'stats' in include_tabs:
        tabs.append({'label': 'stats', 'panel': _stats_panel(data), 'active': False})

    if 'home' in include_tabs:
        tabs.append({'label': 'home', 'panel': _home_panel(data)})

    if 'processors' in include_tabs:
        tabs.append({'label': 'processors', 'panel': _processors_panel(data),  'active': False})
     
    if 'analyses' in include_tabs:
        tabs.append({'label': 'analyses', 'panel': _analyses_panel(data),  'active': False})

    if 'taskqueue' in include_tabs:
        print('TBD:taskqueue tab')
        #tabs.append({'label': 'taskqueue', 'panel': _taskqueue_panel(data),  'active': False})

    tab_buttons, tab_panels = _get_tabs(tabs)

    if 'qa' in include_tabs:
        logger.info('loading qa data')
        qa_data = _get_qa_data(data)
    else:
        qa_data = ''

    if 'stats' in include_tabs:
        logger.info('loading stats data')
        stats_data = _get_stats_data(data)
    else:
        stats_data = ''

    data_dict = _get_data_dict(data)

    grids = ''.join(_get_grids(data, include_tabs))

    buttons = ''.join(_get_buttons(data, include_tabs))

    # Insert tabs pieces into webpage
    html_text = main_html_template
    html_text = html_text.replace('TIMESTAMP', data['timestamp'])
    html_text = html_text.replace('TABBUTTONS', ''.join(tab_buttons))
    html_text = html_text.replace('TABPANELS', ''.join(tab_panels))
    html_text = html_text.replace('BUTTONJS', buttons)
    html_text = html_text.replace('GRIDJS', qa_data + stats_data + data_dict + grids)

    return html_text


def _qa_panel(data):
    panel = ''
    # date selector Start Date to End Date
    # radio button for autofilter
    # radio button for graphs
    # radio button for demographics
    # radio buttons: MR PET EEG
    # radio buttons: emojis for statuses
    # buttons for pivot select

    # Filters
    _projects = sorted(list(data['scans'].PROJECT.unique()))
    _proctypes = sorted(list(data['assessors'].PROCTYPE.unique()))
    _scantypes = sorted(list(data['scans'].SCANTYPE.unique()))
    _sesstypes = sorted(list(data['scans'].SESSTYPE.unique()))
    _dropdowns = ''.join([
        _csv_button('qa'),
        _dropdown_html('qa_projects', 'Projects', _projects),
        _dropdown_html('qa_sesstypes', 'Session Types', _sesstypes),
        _dropdown_html('qa_scantypes', 'Scan Types', _scantypes),
        _dropdown_html('qa_proctypes', 'Processing Types', _proctypes)
    ])

    # Graph
    panel += _top_row(_dropdowns, '', _graph('qa'))

    # Row count badge
    panel += _badge('qa_rowcount')

    # Pivot buttons
    panel += _qa_pivot_buttons()

    return panel


def _qa_pivot_buttons():
    buttons = []

    buttons.append(_pivot_button('qa_scans', 'SCANS'))
    buttons.append(_pivot_button('qa_assessors', 'ASSESSORS'))
    buttons.append(_pivot_button_active('qa_sessions', 'SESSIONS'))
    buttons.append(_pivot_button('qa_subjects', 'SUBJECTS'))
    buttons.append(_pivot_button('qa_projects', 'PROJECTS'))

    return pivot_bar_html_template.replace('PIVOTBUTTONS', ''.join(buttons))


def _stats_pivot_buttons():
    buttons = []

    buttons.append(_pivot_button_active('stats_assessors', 'ASSESSORS'))
    buttons.append(_pivot_button('stats_sessions', 'SESSIONS'))
    buttons.append(_pivot_button('stats_subjects', 'SUBJECTS'))

    return pivot_bar_html_template.replace('PIVOTBUTTONS', ''.join(buttons))


def _pivot_button(ident, label):
    return pivot_button_html_template.replace('ID', ident).replace('LABEL', label)


def _pivot_button_active(ident, label):
    return pivot_button_active_html_template.replace('ID', ident).replace('LABEL', label)


def _stats_groupby_buttons():
    buttons = []

    buttons.append(_groupby_button_active('stats_all', 'No Grouping'))
    buttons.append(_groupby_button('stats_project', 'By Project'))
    buttons.append(_groupby_button('stats_sesstype', 'By Session Type'))
    buttons.append(_groupby_button('stats_site', 'By Site'))

    return groupby_bar_html_template.replace('GROUPBYBUTTONS', ''.join(buttons))


def _groupby_button(ident, label):
    return groupby_button_html_template.replace('ID', ident).replace('LABEL', label)


def _groupby_button_active(ident, label):
    return groupby_button_active_html_template.replace('ID', ident).replace('LABEL', label)


def _csv_button(ident):
    return csv_button_html_template.replace('ID', ident)


def _processors_panel(data):
    panel = ''

    _projects = sorted(data['assessors'].PROJECT.unique())
    _dropdowns = ''.join([
        _csv_button('processors'),
        _dropdown_html('processors_projects', 'Projects', _projects)
    ])
    panel += _top_row(_dropdowns, '', _graph('processors'))

    # Row count badge
    panel += _badge('processors_rowcount')

    return panel


def _analyses_panel(data):
    panel = ''

    # Filters
    _projects = sorted(list(data['assessors'].PROJECT.unique()))
    _investigators = sorted(list(data['analyses'].INVESTIGATOR.unique()))
    _statuses = sorted(list(data['analyses'].STATUS.unique()))

    _dropdowns = ''.join([
        _csv_button('analyses'),
        _dropdown_html('analyses_projects', 'Projects', _projects),
        _dropdown_html('analyses_invest', 'Investigator', _investigators),
        _dropdown_html('analyses_status', 'Status', _statuses),
    ])

    panel += _top_row(_dropdowns, '', '')

    # Row count badge
    panel += _badge('analyses_rowcount')

    return panel


def _dropdown_html(ident, label, options):

    dropdown_options = [_dropdown_option(x) for x in options]
    dropdown_html = dropdown_html_template
    dropdown_html = dropdown_html.replace('ID', ident)
    dropdown_html = dropdown_html.replace('LABEL', label)
    dropdown_html = dropdown_html.replace('OPTIONS', ''.join(dropdown_options))

    return dropdown_html


def _dropdown_option(label):
    return dropdown_option_html_template.replace('LABEL', label).replace('VALUE', label)


def _top_row(filters, groupbys, graphs):
    top_row = top_row_html_template
    top_row = top_row.replace('FILTERS', filters)
    top_row = top_row.replace('GROUPBYS', groupbys)
    top_row = top_row.replace('GRAPHS', graphs)
    return top_row

def _graph(ident):
    return graph_html_template.replace('ID', ident)


def _badge(ident):
    return badge_html_template.replace('ID', ident)


def _stats_panel(data):
    # Tab buttons for pivot select: Assessors or Sessions or Subjects
    panel = ''

    # Filters and Graph in next row
    _projects = sorted(list(data['assessors'].PROJECT.unique()))
    _proctypes = sorted(list(data['stats'].PROCTYPE.unique()))
    _sesstypes = sorted(list(data['stats'].SESSTYPE.unique()))
    _measures = data['stats'].columns
    _dropdowns = ''.join([
        _csv_button('stats'),
        _dropdown_html('stats_projects', 'Projects', _projects),
        _dropdown_html('stats_sesstypes', 'Session Types', _sesstypes ),
        _dropdown_html('stats_proctypes', 'Processing Types', _proctypes),
        _dropdown_html('stats_measures', 'Measures', _measures),
        _dropdown_html('stats_xvariable', 'x-variable', _measures)])

    _groupbys = _stats_groupby_buttons()
    _graphs = ''.join([_graph('stats')])
    panel += _top_row(_dropdowns, _groupbys, _graphs)

    # Row count badge
    panel += _badge('stats_rowcount')

    # Pivot buttons
    panel += _stats_pivot_buttons()

    return panel


def _get_tabs(tabs):
    buttons = []
    panels = []

    for t in tabs:
        tab_label = t['label']
        tab_data = t['panel']
        tab_active = t['active']

        if tab_active:
            tab_button = tab_button_active_html_template
            tab_panel = tab_panel_active_html_template
        else:
            tab_button = tab_button_html_template
            tab_panel = tab_panel_html_template
    
        tab_button = tab_button.replace('ID', tab_label)
        tab_button = tab_button.replace('LABEL', tab_label)

        tab_panel = tab_panel.replace('ID', tab_label)
        tab_panel = tab_panel.replace('LABEL', tab_label)
        tab_panel = tab_panel.replace('PANEL', tab_data)

        buttons.append(tab_button)
        panels.append(tab_panel)

    return buttons, panels


def _get_qa_data(data):
    row_data = _records(data['qa'])
    col_defs = _coldefs(data['qa'])

    qa_data = qa_data_js_template
    qa_data = qa_data.replace('ROWS', json.dumps(row_data, default=str))
    qa_data = qa_data.replace('COLUMNS', json.dumps(col_defs, default=str))

    return qa_data


def _records(df):
    records = df.to_dict('records')
    records = [{k:v for k,v in r.items() if v} for r in records]
    return records


def _coldefs(df):
    return [{'field': c, 'headerName': c} for c in df.columns]


def _get_stats_data(data):
    row_data = _records(data['stats'])
    col_defs = _coldefs(data['stats'])
    stats_data = stats_data_js_template
    stats_data = stats_data.replace('ROWS', json.dumps(row_data, default=str))
    stats_data = stats_data.replace('COLUMNS', json.dumps(col_defs, default=str))

    return stats_data


def _get_data_dict(data):
    proc2stats = data.get('proc2stats', {})
    proj2proctypes = data.get('proj2proctypes', {})
    proj2sesstypes = data.get('proj2sesstypes', {})
    proj2scantypes = data.get('proj2scantypes', {})

    data_dict = data_dict_js_template
    data_dict = data_dict.replace('PROC2STATS', json.dumps(proc2stats, default=str))
    data_dict = data_dict.replace('PROJ2PROCTYPES', json.dumps(proj2proctypes, default=str))
    data_dict = data_dict.replace('PROJ2SESSTYPES', json.dumps(proj2sesstypes, default=str))
    data_dict = data_dict.replace('PROJ2SCANTYPES', json.dumps(proj2scantypes, default=str))

    return data_dict


def _get_grids(data, tabs):
    grids = []

    if 'qa' in tabs:
        # QA initialize with no data loaded
        _label = 'qa'
        _data = []
        _defs = _coldefs(data['qa'])
        _defs = [];
        grids.append(_grid(_label, _data, _defs))

    if 'stats' in tabs:
        # Stats initialize with no data loaded
        _label = 'stats'
        _data = []
        _defs = _coldefs(data['stats'])
        grids.append(_grid(_label, _data, _defs))

    if 'analyses' in tabs:
        # Analyses
        _label = 'analyses'
        _data = _records(data['analyses'])
        _defs = _coldefs(data['analyses'])
        _defs = _hide_columns(_defs, ANALYSES_COLUMNS)
        grids.append(_grid(_label, _data, _defs))

    if 'processors' in tabs:
        # Processors
        _label = 'processors'
        _data = _records(data['processors'])
        _defs = _coldefs(data['processors'])
        _defs = _hide_columns(_defs, PROCESSORS_COLUMNS)
        grids.append(_grid(_label, _data, _defs))

    return grids


def _grid(label, rowdata, coldefs):
    grid_js = grid_js_template
    grid_js = grid_js.replace('ID', label)
    grid_js = grid_js.replace('ROWS', json.dumps(rowdata, default=str))
    grid_js = grid_js.replace('COLUMNS', json.dumps(coldefs, default=str))

    return grid_js


def _hide_columns(column_defs, show_columns):
    for i, c in enumerate(column_defs):
        if c['field'] not in show_columns:
            c['hide'] = True

    return column_defs


def _get_buttons(data, tabs):
    buttons = []

    # Add pre javascript
    buttons.append(_dashboard_pre_js())

    if 'stats' in tabs:
        # Stats dropdowns
        buttons.append(_dropdown_js('stats_projects'))
        buttons.append(_dropdown_js('stats_sesstypes'))
        buttons.append(_dropdown_js('stats_proctypes'))
        buttons.append(_dropdown_js('stats_measures'))
        buttons.append(_dropdown_js('stats_xvariable'))

    if 'qa' in tabs:
        # QA dropdowns
        buttons.append(_dropdown_js('qa_projects'))
        buttons.append(_dropdown_js('qa_proctypes'))
        buttons.append(_dropdown_js('qa_scantypes'))
        buttons.append(_dropdown_js('qa_sesstypes'))

    if 'analyses' in tabs:
        # Analyses dropdowns
        buttons.append(_dropdown_js('analyses_projects'))
        buttons.append(_dropdown_js('analyses_invest'))
        buttons.append(_dropdown_js('analyses_status'))

    if 'processors' in tabs:
        # Processors dropdowns
        buttons.append(_dropdown_js('processors_projects'))

    # Add post javascript
    buttons.append(_dashboard_post_js(tabs))

    return buttons


def _dashboard_pre_js():
    return resources.read_text('dax.exports.assets', 'dashboard_pre.js')


def _dashboard_post_js(tabs):
    logger.info('_dashboard_post_js')
    js_text = resources.read_text('dax.exports.assets', 'dashboard_post.js')

    if 'qa' in tabs:
        logger.info('_dashboard_post_js:qa')
        js_text += resources.read_text('dax.exports.assets', 'dashboard_post_qa.js')

    if 'stats' in tabs:
        logger.info('_dashboard_post_js:stats')
        js_text += resources.read_text('dax.exports.assets', 'dashboard_post_stats.js')

    if 'processors' in tabs:
        logger.info('_dashboard_post_js:processors')
        js_text += resources.read_text('dax.exports.assets', 'dashboard_post_processors.js')

    if 'analyses' in tabs:
        logger.info('_dashboard_post_js:analyses')
        js_text += resources.read_text('dax.exports.assets', 'dashboard_post_analyses.js')

    return js_text


def _dropdown_js(label):
    dropdown_js = dropdown_js_template
    dropdown_js = dropdown_js.replace('ID', label)

    return dropdown_js


def _write_html(html_text, filename):
    logger.info(f'_write_html:{filename}')
    _path = Path(filename)
    _path.write_text(html_text, encoding="utf-8")
