#!/usr/bin/env python3
"""tests/test_org_registry.py — OrgRegistry 单元测试"""

import json
import pathlib
import sys

import pytest

# 确保能 import scripts/org_registry.py
SCRIPTS = pathlib.Path(__file__).resolve().parent.parent / 'scripts'
sys.path.insert(0, str(SCRIPTS))

from org_registry import OrgRegistry  # noqa: E402

# ── 测试用的项目根目录配置 ──

PROJECT_CONFIG = pathlib.Path(__file__).resolve().parent.parent / 'org_config.json'


@pytest.fixture
def reg():
    """用项目实际的 org_config.json 创建 registry。"""
    return OrgRegistry(PROJECT_CONFIG)


# ══ Agent 查询 ══


def test_all_agents_count(reg):
    """应有 11 个 Agent（太子+中书+门下+尚书+六部+早朝）。"""
    assert len(reg.all_agents) == 11


def test_agent_ids(reg):
    ids = reg.agent_ids
    assert 'taizi' in ids
    assert 'zhongshu' in ids
    assert 'menxia' in ids
    assert 'shangshu' in ids
    assert 'hubu' in ids
    assert 'libu' in ids
    assert 'bingbu' in ids
    assert 'xingbu' in ids
    assert 'gongbu' in ids
    assert 'libu_hr' in ids
    assert 'zaochao' in ids


def test_agent_lookup_by_id(reg):
    a = reg.agent('zhongshu')
    assert a is not None
    assert a['label'] == '中书省'
    assert a['role'] == '中书令'


def test_agent_lookup_by_alias(reg):
    """main 是 taizi 的别名。"""
    a = reg.agent('main')
    assert a is not None
    assert a['id'] == 'taizi'
    assert a['label'] == '太子'


def test_layer_of(reg):
    assert reg.layer_of('taizi') == 'triage'
    assert reg.layer_of('zhongshu') == 'planning'
    assert reg.layer_of('menxia') == 'review'
    assert reg.layer_of('shangshu') == 'dispatch'
    assert reg.layer_of('hubu') == 'execution'
    assert reg.layer_of('zaochao') == 'auxiliary'
    assert reg.layer_of('main') == 'triage'  # alias


# ══ AGENT_LABELS ══


def test_agent_labels(reg):
    labels = reg.agent_labels
    assert labels['taizi'] == '太子'
    assert labels['main'] == '太子'
    assert labels['zhongshu'] == '中书省'
    assert labels['menxia'] == '门下省'
    assert labels['shangshu'] == '尚书省'
    assert labels['hubu'] == '户部'
    assert labels['libu'] == '礼部'
    assert labels['zaochao'] == '钦天监'


# ══ ID_LABEL ══


def test_id_label(reg):
    il = reg.id_label
    assert il['zhongshu']['label'] == '中书省'
    assert il['zhongshu']['role'] == '中书令'
    assert il['zhongshu']['duty'] == '起草任务令与优先级'
    assert il['zhongshu']['emoji'] == '📜'
    # alias
    assert il['main']['label'] == '太子'


# ══ OFFICIALS ══


def test_officials(reg):
    officials = reg.officials
    assert len(officials) == 11
    ids = [o['id'] for o in officials]
    assert 'taizi' in ids
    assert 'zaochao' in ids
    # 检查结构
    taizi = next(o for o in officials if o['id'] == 'taizi')
    assert taizi['rank'] == '储君'
    assert taizi['emoji'] == '🤴'


# ══ detect_official ══


def test_detect_official_known(reg):
    role, org = reg.detect_official('hubu')
    assert role == '户部尚书'
    assert org == '户部'


def test_detect_official_alias(reg):
    role, org = reg.detect_official('main')
    assert role == '太子'
    assert org == '太子'


def test_detect_official_unknown(reg):
    role, org = reg.detect_official('nonexistent')
    # fallback 到 dispatch 层
    assert org == '尚书省'


# ══ STATE_ORG_MAP ══


def test_state_org_map(reg):
    m = reg.state_org_map
    assert m['Taizi'] == '太子'
    assert m['Zhongshu'] == '中书省'
    assert m['Menxia'] == '门下省'
    assert m['Assigned'] == '尚书省'
    assert m['Doing'] == '执行中'
    assert m['Done'] == '完成'
    assert m['Blocked'] == '阻塞'
    assert m['Review'] == '尚书省'


# ══ STATE_AGENT_MAP ══


def test_state_agent_map(reg):
    m = reg.state_agent_map
    assert m['Taizi'] == 'taizi'
    assert m['Zhongshu'] == 'zhongshu'
    assert m['Menxia'] == 'menxia'
    assert m['Assigned'] == 'shangshu'
    assert m['Review'] == 'shangshu'
    assert m['Pending'] == 'zhongshu'
    assert m['Doing'] is None
    assert m['Next'] is None


# ══ ORG_AGENT_MAP ══


def test_org_agent_map(reg):
    m = reg.org_agent_map
    assert m['户部'] == 'hubu'
    assert m['礼部'] == 'libu'
    assert m['兵部'] == 'bingbu'
    assert m['刑部'] == 'xingbu'
    assert m['工部'] == 'gongbu'
    assert m['吏部'] == 'libu_hr'
    assert m['中书省'] == 'zhongshu'
    assert m['门下省'] == 'menxia'
    assert m['尚书省'] == 'shangshu'


# ══ Pipeline ══


def test_pipeline_order(reg):
    pipe = reg.pipeline
    keys = [s['key'] for s in pipe]
    assert keys == ['Inbox', 'Taizi', 'Zhongshu', 'Menxia', 'Assigned', 'Doing', 'Review', 'Done']


def test_pipeline_depts(reg):
    pipe = reg.pipeline
    depts = [s['dept'] for s in pipe]
    assert depts == ['皇上', '太子', '中书省', '门下省', '尚书省', '六部', '尚书省', '回奏']


# ══ PIPE_STATE_IDX ══


def test_pipe_state_idx(reg):
    idx = reg.pipe_state_idx
    assert idx['Inbox'] == 0
    assert idx['Taizi'] == 1
    assert idx['Zhongshu'] == 2
    assert idx['Menxia'] == 3
    assert idx['Assigned'] == 4
    assert idx['Doing'] == 5
    assert idx['Review'] == 6
    assert idx['Done'] == 7
    # 来自 fixedStates
    assert idx['Pending'] == 0
    assert idx['Blocked'] == 5
    assert idx['Cancelled'] == 5
    assert idx['Next'] == 4


# ══ STATE_LABELS ══


def test_state_labels(reg):
    sl = reg.state_labels
    assert sl['Taizi'] == '太子分拣'
    assert sl['Zhongshu'] == '中书起草'
    assert sl['Menxia'] == '门下审议'
    assert sl['Assigned'] == '已派发'
    assert sl['Doing'] == '执行中'
    assert sl['Review'] == '待审查'
    assert sl['Done'] == '已完成'
    assert sl['Pending'] == '待处理'
    assert sl['Blocked'] == '阻塞'
    assert sl['Cancelled'] == '已取消'
    assert sl['Next'] == '待执行'


# ══ DEPT_COLOR ══


def test_dept_color(reg):
    dc = reg.dept_color
    assert dc['太子'] == '#e8a040'
    assert dc['中书省'] == '#a07aff'
    assert dc['门下省'] == '#6a9eff'
    assert dc['尚书省'] == '#6aef9a'
    assert dc['皇上'] == '#ffd700'
    assert dc['回奏'] == '#2ecc8a'
    # 六部各自颜色
    assert dc['礼部'] == '#f5c842'
    assert dc['户部'] == '#ff9a6a'
    assert dc['兵部'] == '#ff5270'
    assert dc['刑部'] == '#cc4444'
    assert dc['工部'] == '#44aaff'
    assert dc['吏部'] == '#9b59b6'


# ══ STATE_FLOW ══


def test_state_flow(reg):
    sf = reg.state_flow
    # Pending -> Taizi
    assert sf['Pending'][0] == 'Taizi'
    assert sf['Pending'][1] == '皇上'
    # Taizi -> Zhongshu
    assert sf['Taizi'][0] == 'Zhongshu'
    # Zhongshu -> Menxia
    assert sf['Zhongshu'][0] == 'Menxia'
    # Menxia -> Assigned
    assert sf['Menxia'][0] == 'Assigned'
    # Assigned -> Doing
    assert sf['Assigned'][0] == 'Doing'
    # Doing -> Review
    assert sf['Doing'][0] == 'Review'
    # Review -> Done
    assert sf['Review'][0] == 'Done'
    # Next -> Doing
    assert sf['Next'][0] == 'Doing'


# ══ Permission Matrix ══


def test_permission_matrix(reg):
    m = reg.permission_matrix
    # triage -> planning
    assert m['taizi'] == ['zhongshu']
    # planning -> review + dispatch
    assert 'menxia' in m['zhongshu']
    assert 'shangshu' in m['zhongshu']
    # review -> dispatch + planning (feedback)
    assert 'shangshu' in m['menxia']
    assert 'zhongshu' in m['menxia']
    # dispatch -> planning + review + all execution
    assert 'zhongshu' in m['shangshu']
    assert 'menxia' in m['shangshu']
    assert 'hubu' in m['shangshu']
    assert 'libu' in m['shangshu']
    assert 'bingbu' in m['shangshu']
    assert 'xingbu' in m['shangshu']
    assert 'gongbu' in m['shangshu']
    assert 'libu_hr' in m['shangshu']
    # execution -> dispatch
    assert m['hubu'] == ['shangshu']
    assert m['gongbu'] == ['shangshu']
    # auxiliary -> none
    assert m['zaochao'] == []


# ══ AGENT_META ══


def test_agent_meta(reg):
    am = reg.agent_meta
    assert am['zhongshu']['name'] == '中书令'
    assert am['zhongshu']['icon'] == '📜'
    assert am['zaochao']['name'] == '朝报官'


# ══ API Response ══


def test_api_response_keys(reg):
    resp = reg.to_api_response()
    assert 'version' in resp
    assert 'layers' in resp
    assert 'pipeline' in resp
    assert 'pipeStateIdx' in resp
    assert 'stateLabels' in resp
    assert 'deptColor' in resp
    assert 'agentLabels' in resp
    assert 'depts' in resp
    assert 'permissionMatrix' in resp


# ══ 与现有硬编码的等价性验证 ══


def test_equivalence_state_org_map(reg):
    """验证与 kanban_update.py 原 STATE_ORG_MAP 等价。"""
    expected = {
        'Taizi': '太子', 'Zhongshu': '中书省', 'Menxia': '门下省', 'Assigned': '尚书省',
        'Doing': '执行中', 'Review': '尚书省', 'Done': '完成', 'Blocked': '阻塞',
    }
    actual = reg.state_org_map
    for k, v in expected.items():
        assert actual[k] == v, f'STATE_ORG_MAP[{k}]: expected {v}, got {actual.get(k)}'


def test_equivalence_org_agent_map(reg):
    """验证与 kanban_update.py 原 _ORG_AGENT_MAP 等价。"""
    expected = {
        '礼部': 'libu', '户部': 'hubu', '兵部': 'bingbu',
        '刑部': 'xingbu', '工部': 'gongbu', '吏部': 'libu_hr',
        '中书省': 'zhongshu', '门下省': 'menxia', '尚书省': 'shangshu',
    }
    actual = reg.org_agent_map
    for k, v in expected.items():
        assert actual[k] == v, f'ORG_AGENT_MAP[{k}]: expected {v}, got {actual.get(k)}'
