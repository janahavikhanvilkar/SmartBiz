import json
import os
from datetime import datetime, timezone
from flask import Blueprint, render_template, request, jsonify, session
from werkzeug.utils import secure_filename
from models.models import (
    db, AIAgent, AgentTask, AgentMessage, AgentMemory, AgentExecutionLog,
    KnowledgeDocument, WorkflowRule, IntegrationConnector, ActivityLog, HITLReview
)
from services.agent_service import AVAILABLE_TOOLS, create_and_run_agent_task, trigger_workflow_event
from services.rag_service import ingest_document, rag_answer
from services.security_service import scan_prompt_security
from utils.file_parser import extract_text_from_file, clean_extracted_text
from utils.helpers import login_required, admin_required, get_current_user, log_activity

agents_bp = Blueprint('agents', __name__)


# =============================================================================
# FRONTEND PAGES
# =============================================================================

@agents_bp.route('/agents')
@login_required
def manage_agents():
    agents = AIAgent.query.order_by(AIAgent.is_builtin.desc(), AIAgent.id.asc()).all()
    total_cost = round(sum(a.cost_spent_usd or 0 for a in agents), 2)
    total_tasks = sum(a.tasks_completed or 0 for a in agents)
    active_count = sum(1 for a in agents if a.status == 'Active')
    avg_conf = round(sum(a.avg_confidence or 0 for a in agents) / max(1, len(agents)), 1)
    return render_template(
        'agents/manage.html',
        agents=agents,
        available_tools=AVAILABLE_TOOLS,
        summary={'total': len(agents), 'active': active_count, 'tasks': total_tasks, 'cost': total_cost, 'avg_conf': avg_conf}
    )


@agents_bp.route('/agent-tasks')
@login_required
def task_board():
    user = get_current_user()
    role = (user.role or '').upper() if user else 'ADMIN'
    query = AgentTask.query.order_by(AgentTask.created_at.desc())
    if role != 'ADMIN':
        query = query.filter(
            (AgentTask.department_code == role) | (AgentTask.assigned_by_user_id == user.id)
        )
    tasks = query.limit(50).all()
    agents = AIAgent.query.order_by(AIAgent.name.asc()).all()
    pending_approval = sum(1 for t in tasks if t.status == 'Awaiting Approval')
    blocked_count = sum(1 for t in tasks if t.status == 'Blocked')
    completed_count = sum(1 for t in tasks if t.status == 'Completed')
    return render_template(
        'agents/tasks.html',
        tasks=tasks,
        agents=agents,
        stats={'total': len(tasks), 'pending': pending_approval, 'blocked': blocked_count, 'completed': completed_count}
    )


@agents_bp.route('/agents/live')
@login_required
def live_activity():
    agents = AIAgent.query.all()
    messages = AgentMessage.query.order_by(AgentMessage.created_at.desc()).limit(40).all()
    activities = ActivityLog.query.order_by(ActivityLog.created_at.desc()).limit(30).all()
    return render_template('agents/live.html', agents=agents, messages=messages, activities=activities)


@agents_bp.route('/rag')
@login_required
def rag_studio():
    docs = KnowledgeDocument.query.order_by(KnowledgeDocument.created_at.desc()).all()
    return render_template('agents/rag.html', documents=docs)


@agents_bp.route('/integrations')
@login_required
def integrations_hub():
    connectors = IntegrationConnector.query.order_by(IntegrationConnector.id.asc()).all()
    rules = WorkflowRule.query.order_by(WorkflowRule.id.asc()).all()
    agents = AIAgent.query.order_by(AIAgent.name.asc()).all()
    return render_template('agents/integrations.html', connectors=connectors, rules=rules, agents=agents)


# =============================================================================
# AI AGENT MANAGEMENT REST APIs
# =============================================================================

@agents_bp.route('/api/agents', methods=['GET'])
@login_required
def api_list_agents():
    agents = AIAgent.query.order_by(AIAgent.id.asc()).all()
    return jsonify({'success': True, 'agents': [a.to_dict() for a in agents]})


@agents_bp.route('/api/agents', methods=['POST'])
@admin_required
def api_create_agent():
    data = request.get_json(silent=True) or {}
    name = (data.get('name') or '').strip()
    if not name:
        return jsonify({'success': False, 'error': 'Agent name is required'}), 400

    codename = (data.get('codename') or name.lower().replace(' ', '-')).strip()[:55]
    if AIAgent.query.filter_by(codename=codename).first():
        codename = f"{codename}-{AIAgent.query.count() + 1}"

    allowed_tools = data.get('allowed_tools') or ['rag_search']
    valid_tool_names = {t['name'] for t in AVAILABLE_TOOLS}
    filtered_tools = [t for t in allowed_tools if t in valid_tool_names]

    agent = AIAgent(
        name=name,
        codename=codename,
        role_title=(data.get('role_title') or 'Enterprise AI Employee').strip(),
        department_code=(data.get('department_code') or 'COMPLIANCE').upper(),
        specialty=(data.get('specialty') or 'research').lower(),
        avatar_icon=data.get('avatar_icon') or 'bi-robot',
        accent_color=data.get('accent_color') or 'primary',
        description=(data.get('description') or '').strip(),
        system_prompt=(data.get('system_prompt') or f"You are {name}, an enterprise AI employee.").strip(),
        model_name=data.get('model_name') or 'gemini-2.5-flash',
        status='Active',
        autonomy_level=data.get('autonomy_level') or 'Supervised',
        allowed_tools=json.dumps(filtered_tools),
        max_cost_per_task=float(data.get('max_cost_per_task') or 0.50),
        daily_budget_usd=float(data.get('daily_budget_usd') or 25.0),
        is_builtin=False
    )
    db.session.add(agent)
    db.session.commit()
    log_activity("Agent Created", "Agents", f"Created AI Agent '{agent.name}' ({agent.department_code}) with tools: {filtered_tools}")
    return jsonify({'success': True, 'agent': agent.to_dict()}), 201


@agents_bp.route('/api/agents/<int:agent_id>/toggle', methods=['POST'])
@admin_required
def api_toggle_agent(agent_id):
    agent = db.session.get(AIAgent, agent_id)
    if not agent:
        return jsonify({'success': False, 'error': 'Agent not found'}), 404
    agent.status = 'Paused' if agent.status == 'Active' else 'Active'
    db.session.commit()
    log_activity("Agent Status Updated", "Agents", f"{agent.name} status changed to {agent.status}")
    return jsonify({'success': True, 'agent': agent.to_dict()})


@agents_bp.route('/api/agents/<int:agent_id>', methods=['DELETE'])
@admin_required
def api_delete_agent(agent_id):
    agent = db.session.get(AIAgent, agent_id)
    if not agent:
        return jsonify({'success': False, 'error': 'Agent not found'}), 404
    if agent.is_builtin:
        return jsonify({'success': False, 'error': 'Built-in core agents cannot be deleted. Pause them instead.'}), 400
    name = agent.name
    db.session.delete(agent)
    db.session.commit()
    log_activity("Agent Deleted", "Agents", f"Deleted custom AI agent '{name}'")
    return jsonify({'success': True})


@agents_bp.route('/api/agents/<int:agent_id>/memories', methods=['GET'])
@login_required
def api_agent_memories(agent_id):
    mems = AgentMemory.query.filter_by(agent_id=agent_id).order_by(AgentMemory.importance.desc(), AgentMemory.id.desc()).limit(25).all()
    return jsonify({'success': True, 'memories': [m.to_dict() for m in mems]})


# =============================================================================
# TASK ORCHESTRATION & MULTI-AGENT COMMUNICATION APIs
# =============================================================================

@agents_bp.route('/api/agent-tasks', methods=['GET'])
@login_required
def api_list_tasks():
    tasks = AgentTask.query.order_by(AgentTask.created_at.desc()).limit(50).all()
    return jsonify({'success': True, 'tasks': [t.to_dict() for t in tasks]})


@agents_bp.route('/api/agent-tasks/orchestrate', methods=['POST'])
@login_required
def api_orchestrate_task():
    data = request.get_json(silent=True) or {}
    title = (data.get('title') or '').strip()
    description = (data.get('description') or '').strip()
    if not title or not description:
        return jsonify({'success': False, 'error': 'Title and description are required.'}), 400

    user = get_current_user()
    agent_id = data.get('agent_id')
    agent_id = int(agent_id) if agent_id not in (None, '', 'auto') else None

    task = create_and_run_agent_task(
        title=title,
        description=description,
        task_type=(data.get('task_type') or 'general').lower(),
        priority=data.get('priority') or 'Medium',
        agent_id=agent_id,
        assigned_by_user_id=user.id if user else None,
        assigned_by_name=user.name if user else 'User',
        multi_agent=bool(data.get('multi_agent', True)),
        source_ip=request.remote_addr or '127.0.0.1'
    )
    return jsonify({'success': True, 'task': task.to_dict()}), 201


@agents_bp.route('/api/agent-tasks/<int:task_id>/messages', methods=['GET'])
@login_required
def api_task_messages(task_id):
    msgs = AgentMessage.query.filter_by(task_id=task_id).order_by(AgentMessage.created_at.asc(), AgentMessage.id.asc()).all()
    return jsonify({'success': True, 'messages': [m.to_dict() for m in msgs]})


@agents_bp.route('/api/agent-tasks/<int:task_id>/review', methods=['POST'])
@login_required
def api_review_agent_task(task_id):
    task = db.session.get(AgentTask, task_id)
    if not task:
        return jsonify({'success': False, 'error': 'Task not found'}), 404
    data = request.get_json(silent=True) or {}
    decision = (data.get('decision') or 'Approved').capitalize()
    comment = (data.get('comment') or '').strip()
    user = get_current_user()

    if decision not in ('Approved', 'Rejected'):
        return jsonify({'success': False, 'error': 'Invalid decision'}), 400

    task.hitl_status = decision
    task.status = 'Completed' if decision == 'Approved' else 'Failed'
    task.completed_at = datetime.now(timezone.utc)

    # Sync mirrored HITLReview if present
    hitl = HITLReview.query.filter_by(task_type='agent_task', task_id=task.id).first()
    if hitl:
        hitl.action = decision
        hitl.comment = comment
        hitl.reviewer_id = user.id if user else None
        hitl.reviewer_name = user.name if user else 'Supervisor'
        hitl.completed_at = datetime.now(timezone.utc)

    db.session.add(AgentMessage(
        task_id=task.id,
        sender_type='human',
        sender_name=user.name if user else 'Supervisor',
        receiver_name=task.assigned_agent.name if task.assigned_agent else 'All',
        message_type='approval',
        content=f"Supervisor {decision} task {task.task_code}. {comment}".strip()
    ))
    db.session.commit()
    log_activity(f"Agent Task {decision}", "Agents", f"{user.name if user else 'User'} {decision.lower()} {task.task_code}")
    return jsonify({'success': True, 'task': task.to_dict()})


# =============================================================================
# RAG KNOWLEDGE BASE APIs
# =============================================================================

@agents_bp.route('/api/rag/documents', methods=['GET'])
@login_required
def api_list_rag_docs():
    docs = KnowledgeDocument.query.order_by(KnowledgeDocument.created_at.desc()).all()
    return jsonify({'success': True, 'documents': [d.to_dict() for d in docs]})


@agents_bp.route('/api/rag/documents', methods=['POST'])
@login_required
def api_upload_rag_doc():
    user = get_current_user()
    if request.is_json:
        data = request.get_json(silent=True) or {}
        title = (data.get('title') or '').strip()
        content = (data.get('content') or '').strip()
        dept = data.get('department_code') or 'ALL'
        cat = data.get('category') or 'Policy'
        fname = data.get('file_name') or ''
        stype = 'text'
    else:
        title = (request.form.get('title') or '').strip()
        content = (request.form.get('content') or '').strip()
        dept = request.form.get('department_code') or 'ALL'
        cat = request.form.get('category') or 'Policy'
        fname = ''
        stype = 'text'
        if 'file' in request.files and request.files['file'].filename:
            f = request.files['file']
            fname = secure_filename(f.filename)
            upload_dir = os.path.join(os.getcwd(), 'uploads')
            os.makedirs(upload_dir, exist_ok=True)
            fpath = os.path.join(upload_dir, fname)
            f.save(fpath)
            content = clean_extracted_text(extract_text_from_file(fpath))
            stype = os.path.splitext(fname)[1].lstrip('.') or 'upload'
            if not title:
                title = fname

    if not content:
        return jsonify({'success': False, 'error': 'Document content or readable file is required.'}), 400

    # Security scan ingested RAG content against indirect prompt injection
    sec = scan_prompt_security(content, user_label=user.name if user else 'User', source_ip=request.remote_addr or '127.0.0.1')
    if sec['blocked']:
        return jsonify({'success': False, 'error': f"Document blocked by Security Firewall: {', '.join(sec['findings'])}"}), 400

    doc = ingest_document(
        title=title or 'Enterprise Knowledge Doc',
        content=sec['sanitized_text'],
        department_code=dept,
        category=cat,
        file_name=fname,
        source_type=stype,
        uploaded_by=user.name if user else 'Admin'
    )
    log_activity("RAG Document Indexed", "RAG", f"Indexed '{doc.title}' ({doc.chunk_count} chunks) into {doc.department_code}")
    return jsonify({'success': True, 'document': doc.to_dict()}), 201


@agents_bp.route('/api/rag/query', methods=['POST'])
@login_required
def api_rag_query():
    data = request.get_json(silent=True) or {}
    query = (data.get('query') or '').strip()
    dept = data.get('department_code') or None
    if not query:
        return jsonify({'success': False, 'error': 'Query is required.'}), 400

    user = get_current_user()
    sec = scan_prompt_security(query, user_label=user.name if user else 'User', source_ip=request.remote_addr or '127.0.0.1')
    if sec['blocked']:
        return jsonify({'success': False, 'error': f"Blocked by Prompt Injection Firewall (risk {sec['risk_score']}/100).", 'security': sec}), 400

    result = rag_answer(sec['sanitized_text'], department_code=dept, top_k=int(data.get('top_k') or 4))
    result['security'] = sec
    return jsonify({'success': True, **result})


# =============================================================================
# WORKFLOW AUTOMATION & EXTERNAL INTEGRATIONS APIs
# =============================================================================

@agents_bp.route('/api/workflows/rules', methods=['GET'])
@login_required
def api_list_rules():
    rules = WorkflowRule.query.order_by(WorkflowRule.id.asc()).all()
    return jsonify({'success': True, 'rules': [r.to_dict() for r in rules]})


@agents_bp.route('/api/workflows/rules', methods=['POST'])
@admin_required
def api_create_rule():
    data = request.get_json(silent=True) or {}
    name = (data.get('name') or '').strip()
    trigger_event = (data.get('trigger_event') or 'ticket_created').strip()
    if not name:
        return jsonify({'success': False, 'error': 'Rule name is required'}), 400
    rule = WorkflowRule(
        name=name,
        description=(data.get('description') or '').strip(),
        trigger_event=trigger_event,
        target_agent_id=int(data['target_agent_id']) if data.get('target_agent_id') else None,
        action_type=data.get('action_type') or 'delegate_agent',
        is_active=True
    )
    db.session.add(rule)
    db.session.commit()
    return jsonify({'success': True, 'rule': rule.to_dict()}), 201


@agents_bp.route('/api/workflows/trigger', methods=['POST'])
@login_required
def api_trigger_workflow():
    data = request.get_json(silent=True) or {}
    event_name = (data.get('event_name') or 'ticket_created').strip()
    title = (data.get('title') or f'Triggered event: {event_name}').strip()
    desc = (data.get('description') or f'Automated workflow trigger payload for {event_name}.').strip()
    executed = trigger_workflow_event(event_name, title, desc)
    return jsonify({'success': True, 'event_name': event_name, 'executed': executed})


@agents_bp.route('/api/integrations', methods=['GET'])
@login_required
def api_list_integrations():
    conns = IntegrationConnector.query.order_by(IntegrationConnector.id.asc()).all()
    return jsonify({'success': True, 'connectors': [c.to_dict() for c in conns]})


@agents_bp.route('/api/integrations/<int:conn_id>/test', methods=['POST'])
@login_required
def api_test_integration(conn_id):
    conn = db.session.get(IntegrationConnector, conn_id)
    if not conn:
        return jsonify({'success': False, 'error': 'Connector not found'}), 404
    conn.events_sent = (conn.events_sent or 0) + 1
    conn.last_sync_at = datetime.now(timezone.utc)
    if conn.status == 'Disconnected':
        conn.status = 'Simulated'
    db.session.commit()
    log_activity("Integration Tested", "Integrations", f"Dispatched health-check event to {conn.name} ({conn.provider})")
    return jsonify({'success': True, 'message': f"Health check dispatched to {conn.name} (OK).", 'connector': conn.to_dict()})


@agents_bp.route('/api/activity/live', methods=['GET'])
@login_required
def api_live_activity():
    msgs = AgentMessage.query.order_by(AgentMessage.created_at.desc(), AgentMessage.id.desc()).limit(25).all()
    logs = ActivityLog.query.order_by(ActivityLog.created_at.desc(), ActivityLog.id.desc()).limit(20).all()
    agents = AIAgent.query.all()
    return jsonify({
        'success': True,
        'timestamp': datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC'),
        'messages': [m.to_dict() for m in msgs],
        'activities': [l.to_dict() for l in logs],
        'agent_status': [{'id': a.id, 'name': a.name, 'status': a.status, 'tasks_completed': a.tasks_completed, 'avg_latency_ms': round(a.avg_latency_ms or 0)} for a in agents]
    })
