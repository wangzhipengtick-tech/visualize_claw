#!/usr/bin/env python3
"""
org_registry.py — 中央组织架构配置加载器

读取 org_config.json，自动派生所有映射表（STATE_ORG_MAP、STATE_AGENT_MAP、
ORG_AGENT_MAP、AGENT_LABELS、权限矩阵等），为全项目提供唯一数据源。

用法：
    from org_registry import get_registry
    reg = get_registry()
    STATE_ORG_MAP = reg.state_org_map
"""

import json
import os
import pathlib

_CONFIG_PATH = pathlib.Path(
    os.environ.get(
        'ORG_CONFIG_PATH',
        str(pathlib.Path(__file__).resolve().parent.parent / 'org_config.json'),
    )
)

# 固定的层级 key 顺序（流水线顺序）
_PIPELINE_LAYERS = ('triage', 'planning', 'review', 'dispatch')


class OrgRegistry:
    """读取 org_config.json 并派生所有映射表。初始化后只读，线程安全。"""

    def __init__(self, config_path=None):
        p = pathlib.Path(config_path) if config_path else _CONFIG_PATH
        self._raw = json.loads(p.read_text(encoding='utf-8'))
        self._layers = self._raw.get('layers', {})
        self._fixed_states = self._raw.get('fixedStates', {})
        self._extra_colors = self._raw.get('extraColors', {})
        self._build_indexes()

    # ── 内部索引构建 ──

    def _build_indexes(self):
        self._all_agents = []
        self._agent_by_id = {}
        self._agent_layer = {}
        self._layer_agents = {}

        for layer_key, layer in self._layers.items():
            agents = layer.get('agents', [])
            self._layer_agents[layer_key] = agents
            for agent in agents:
                self._all_agents.append(agent)
                self._agent_by_id[agent['id']] = agent
                self._agent_layer[agent['id']] = layer_key
                for alias in agent.get('aliases', []):
                    self._agent_by_id[alias] = agent
                    self._agent_layer[alias] = layer_key

    # ── Agent 查询 ──

    @property
    def all_agents(self):
        """所有 Agent（按配置顺序）。"""
        return list(self._all_agents)

    @property
    def agent_ids(self):
        """所有 Agent ID（不含别名）。"""
        return [a['id'] for a in self._all_agents]

    def agent(self, agent_id):
        """按 id 或别名查找 Agent。"""
        return self._agent_by_id.get(agent_id)

    def layer_of(self, agent_id):
        """返回该 Agent 所属的层级 key。"""
        return self._agent_layer.get(agent_id)

    # ── AGENT_LABELS: {agent_id: display_label} ──

    @property
    def agent_labels(self):
        result = {}
        for agent in self._all_agents:
            result[agent['id']] = agent['label']
            for alias in agent.get('aliases', []):
                result[alias] = agent['label']
        return result

    # ── ID_LABEL: {agent_id: {label, role, duty, emoji}} ──

    @property
    def id_label(self):
        result = {}
        for agent in self._all_agents:
            entry = {
                'label': agent['label'],
                'role': agent['role'],
                'duty': agent['duty'],
                'emoji': agent['emoji'],
            }
            result[agent['id']] = entry
            for alias in agent.get('aliases', []):
                result[alias] = entry
        return result

    # ── OFFICIALS: [{id, label, role, emoji, rank}] ──

    @property
    def officials(self):
        return [
            {
                'id': a['id'],
                'label': a['label'],
                'role': a['role'],
                'emoji': a['emoji'],
                'rank': a.get('rank', ''),
            }
            for a in self._all_agents
        ]

    # ── detect_official(agent_id) -> (role, org_label) ──

    def detect_official(self, agent_id):
        agent = self._agent_by_id.get(agent_id)
        if agent:
            org = agent.get('orgName', agent['label'])
            return (agent['role'], org)
        # fallback: dispatch 层第一个 agent
        dispatch = self._layers.get('dispatch', {})
        dispatch_agents = dispatch.get('agents', [])
        if dispatch_agents:
            a = dispatch_agents[0]
            return (a['role'], a.get('orgName', a['label']))
        return ('尚书令', '尚书省')

    # ── STATE_ORG_MAP: {stateName: org_display_label} ──

    @property
    def state_org_map(self):
        result = {}
        for layer in self._layers.values():
            sn = layer.get('stateName')
            if sn:
                result[sn] = layer['displayName']
        # 固定状态
        result['Doing'] = '执行中'
        result['Done'] = '完成'
        result['Blocked'] = '阻塞'
        # Review 状态归属 dispatch 层
        dispatch = self._layers.get('dispatch', {})
        result['Review'] = dispatch.get('displayName', '尚书省')
        return result

    # ── STATE_AGENT_MAP: {stateName: agent_id} ──

    @property
    def state_agent_map(self):
        result = {}
        for layer in self._layers.values():
            sn = layer.get('stateName')
            if sn and layer.get('agents'):
                result[sn] = layer['agents'][0]['id']
        # Pending 默认 planning 层
        planning = self._layers.get('planning', {})
        if planning.get('agents'):
            result['Pending'] = planning['agents'][0]['id']
        # Review 归 dispatch 层
        dispatch = self._layers.get('dispatch', {})
        if dispatch.get('agents'):
            result['Review'] = dispatch['agents'][0]['id']
        # Doing/Next 为 None（需从 org 推断）
        result['Doing'] = None
        result['Next'] = None
        return result

    # ── ORG_AGENT_MAP: {org_display_name: agent_id} ──

    @property
    def org_agent_map(self):
        result = {}
        for agent in self._all_agents:
            org = agent.get('orgName')
            if org:
                result[org] = agent['id']
            result[agent['label']] = agent['id']
        return result

    # ── SOUL_DEPLOY_MAP: {agent_id: agent_id} ──

    @property
    def soul_deploy_map(self):
        return {a['id']: a['id'] for a in self._all_agents}

    # ── Pipeline (前端 PIPE 数组) ──

    @property
    def pipeline(self):
        stages = []
        # Inbox（固定）
        inbox = self._fixed_states.get('Inbox', {})
        stages.append({
            'key': 'Inbox',
            'dept': inbox.get('dept', '皇上'),
            'icon': inbox.get('icon', '👑'),
            'action': inbox.get('action', '下旨'),
        })
        # 四大层级
        for layer_key in _PIPELINE_LAYERS:
            layer = self._layers.get(layer_key)
            if not layer or not layer.get('stateName'):
                continue
            stages.append({
                'key': layer['stateName'],
                'dept': layer.get('pipelineDept', layer['displayName']),
                'icon': layer['icon'],
                'action': layer['action'],
            })
        # Doing（execution 层）
        exec_layer = self._layers.get('execution', {})
        stages.append({
            'key': 'Doing',
            'dept': exec_layer.get('pipelineDept', '六部'),
            'icon': exec_layer.get('icon', '⚙️'),
            'action': exec_layer.get('action', '执行'),
        })
        # Review（固定）
        review_fs = self._fixed_states.get('Review', {})
        stages.append({
            'key': 'Review',
            'dept': review_fs.get('dept', '尚书省'),
            'icon': review_fs.get('icon', '🔎'),
            'action': review_fs.get('action', '汇总'),
        })
        # Done（固定）
        done_fs = self._fixed_states.get('Done', {})
        stages.append({
            'key': 'Done',
            'dept': done_fs.get('dept', '回奏'),
            'icon': done_fs.get('icon', '✅'),
            'action': done_fs.get('action', '完成'),
        })
        return stages

    # ── PIPE_STATE_IDX ──

    @property
    def pipe_state_idx(self):
        pipe = self.pipeline
        idx = {}
        for i, stage in enumerate(pipe):
            idx[stage['key']] = i
        for state_name, meta in self._fixed_states.items():
            if state_name not in idx and 'pipeIndex' in meta:
                idx[state_name] = meta['pipeIndex']
        return idx

    # ── STATE_LABELS ──

    @property
    def state_labels(self):
        result = {}
        for layer in self._layers.values():
            sn = layer.get('stateName')
            sl = layer.get('stateLabel')
            if sn and sl:
                result[sn] = sl
        for state_name, meta in self._fixed_states.items():
            if 'label' in meta:
                result[state_name] = meta['label']
        # execution 层的 stateLabel 映射到 Doing
        exec_layer = self._layers.get('execution', {})
        if exec_layer.get('stateLabel'):
            result['Doing'] = exec_layer['stateLabel']
        return result

    # ── DEPT_COLOR ──

    @property
    def dept_color(self):
        result = {}
        for layer in self._layers.values():
            pd = layer.get('pipelineDept')
            if pd:
                result[pd] = layer['color']
            for agent in layer.get('agents', []):
                org = agent.get('orgName')
                if org:
                    result[org] = agent.get('color', layer['color'])
                result[agent['label']] = agent.get('color', layer['color'])
        result.update(self._extra_colors)
        return result

    # ── STATE_FLOW（手动推进用） ──

    @property
    def state_flow(self):
        pipe = self.pipeline
        result = {}
        for i, stage in enumerate(pipe):
            if i < len(pipe) - 1:
                nxt = pipe[i + 1]
                result[stage['key']] = (
                    nxt['key'],
                    stage['dept'],
                    nxt['dept'],
                    f'{stage["dept"]}{stage["action"]}完毕，转{nxt["dept"]}{nxt["action"]}',
                )
        # Pending -> triage
        triage = self._layers.get('triage', {})
        if triage.get('stateName'):
            td = triage.get('pipelineDept', triage['displayName'])
            result['Pending'] = (
                triage['stateName'], '皇上', td,
                f'待处理旨意转交{td}{triage.get("action", "分拣")}',
            )
        # Next -> Doing
        exec_layer = self._layers.get('execution', {})
        dispatch = self._layers.get('dispatch', {})
        ed = exec_layer.get('pipelineDept', '六部')
        dd = dispatch.get('pipelineDept', dispatch.get('displayName', '尚书省'))
        result['Next'] = ('Doing', dd, ed, '待执行任务开始执行')
        return result

    # ── 权限矩阵（自动派生） ──

    @property
    def permission_matrix(self):
        matrix = {}
        triage_ids = [a['id'] for a in self._layer_agents.get('triage', [])]
        planning_ids = [a['id'] for a in self._layer_agents.get('planning', [])]
        review_ids = [a['id'] for a in self._layer_agents.get('review', [])]
        dispatch_ids = [a['id'] for a in self._layer_agents.get('dispatch', [])]
        execution_ids = [a['id'] for a in self._layer_agents.get('execution', [])]
        auxiliary_ids = [a['id'] for a in self._layer_agents.get('auxiliary', [])]

        for aid in triage_ids:
            matrix[aid] = list(planning_ids)
        for aid in planning_ids:
            matrix[aid] = list(review_ids) + list(dispatch_ids)
        for aid in review_ids:
            matrix[aid] = list(dispatch_ids) + list(planning_ids)
        for aid in dispatch_ids:
            matrix[aid] = list(planning_ids) + list(review_ids) + list(execution_ids)
        for aid in execution_ids:
            matrix[aid] = list(dispatch_ids)
        for aid in auxiliary_ids:
            matrix[aid] = []
        return matrix

    # ── AGENT_META (edict API) ──

    @property
    def agent_meta(self):
        result = {}
        for agent in self._all_agents:
            result[agent['id']] = {
                'name': agent.get('role', agent['label']),
                'role': agent.get('duty', ''),
                'icon': agent['emoji'],
            }
        return result

    # ── 完整 API 响应 ──

    def to_api_response(self):
        return {
            'version': self._raw.get('version', 1),
            'layers': self._raw.get('layers', {}),
            'pipeline': self.pipeline,
            'pipeStateIdx': self.pipe_state_idx,
            'stateLabels': self.state_labels,
            'deptColor': self.dept_color,
            'agentLabels': self.agent_labels,
            'depts': self.officials,
            'permissionMatrix': self.permission_matrix,
        }


# ── 模块级单例 ──

_registry = None


def get_registry(config_path=None):
    """获取或创建 OrgRegistry 单例。"""
    global _registry
    if _registry is None:
        _registry = OrgRegistry(config_path)
    return _registry


def reload_registry(config_path=None):
    """强制重新加载配置（如编辑了 org_config.json 后）。"""
    global _registry
    _registry = OrgRegistry(config_path)
    return _registry
