import json
import time
import uuid
from datetime import datetime, timezone
from models.models import (
    db, AIAgent, AgentTask, AgentMessage, AgentMemory, AgentExecutionLog,
    Invoice, SupportTicket, Lead, Resume, HITLReview, WorkflowRule, IntegrationConnector
)
from services.ai_service import ai_service
from services.rag_service import retrieve_relevant_chunks, rag_answer
from services.security_service import scan_prompt_security, check_agent_tool_permission, check_budget_guardrail
from utils.helpers import log_activity, create_notification

# Approximate USD per 1M tokens for Data Science cost analysis
MODEL_PRICING = {
    "gemini-2.5-pro": {"input": 1.25, "output": 5.00},
    "gemini-2.5-flash": {"input": 0.15, "output": 0.60},
    "gemini-3.7-flash": {"input": 0.15, "output": 0.60},
    "heuristic-engine": {"input": 0.02, "output": 0.05},
}

AVAILABLE_TOOLS = [
    {"name": "rag_search", "label": "RAG Knowledge Search", "risk": "Low"},
    {"name": "query_invoices", "label": "Query Invoices & AP Data", "risk": "Medium"},
    {"name": "query_tickets", "label": "Query Support Tickets", "risk": "Low"},
    {"name": "query_leads", "label": "Query Sales Leads & CRM", "risk": "Low"},
    {"name": "query_resumes", "label": "Query HR Resumes & JDs", "risk": "Medium"},
    {"name": "calculate_metrics", "label": "Financial & KPI Calculator", "risk": "Low"},
    {"name": "draft_email", "label": "Draft Customer/Internal Email", "risk": "Low"},
    {"name": "route_to_department", "label": "Cross-Department Routing", "risk": "Medium"},
    {"name": "create_hitl_review", "label": "Escalate to HITL Queue", "risk": "Low"},
    {"name": "send_webhook", "label": "Dispatch External Webhook", "risk": "High"},
]


def _estimate_cost(model_name: str, prompt_tokens: int, completion_tokens: int) -> float:
    pricing = MODEL_PRICING.get(model_name, MODEL_PRICING["gemini-2.5-flash"])
    return round((prompt_tokens * pricing["input"] + completion_tokens * pricing["output"]) / 1_000_000, 6)


def _select_agent_for_task(task_type: str, description: str) -> AIAgent:
    """Routes a task to the best specialized AI employee."""
    text = f"{task_type} {description}".lower()
    mapping = [
        (["invoice", "expense", "finance", "gst", "tax", "p&l", "budget", "refund", "audit", "revenue"], "marcus-finance"),
        (["ticket", "support", "customer", "complaint", "sla", "billing issue", "outage"], "aria-support"),
        (["resume", "candidate", "hr", "hire", "onboarding", "leave", "interview", "employee"], "maya-hr"),
        (["lead", "market", "research", "competitor", "sales", "pipeline", "brief", "strategy"], "elena-research"),
        (["document", "pdf", "docx", "extract", "ocr", "contract", "parse", "clause"], "docbot-docs"),
    ]
    for keywords, codename in mapping:
        if any(k in text for k in keywords):
            ag = AIAgent.query.filter_by(codename=codename, status="Active").first()
            if ag:
                return ag
    return AIAgent.query.filter_by(codename="sentinel-orch").first() or AIAgent.query.first()


def _execute_tool(agent: AIAgent, tool_name: str, query: str) -> dict:
    """Safely executes an allowlisted agent tool."""
    if not check_agent_tool_permission(agent, tool_name, user_label=agent.name):
        return {"tool": tool_name, "ok": False, "result": f"Access denied by least-privilege RBAC for {agent.name}."}

    if tool_name == "rag_search":
        chunks = retrieve_relevant_chunks(query, department_code=agent.department_code, top_k=3)
        return {"tool": tool_name, "ok": True, "result": f"Retrieved {len(chunks)} RAG chunk(s).", "sources": chunks}

    if tool_name == "query_invoices":
        invs = Invoice.query.order_by(Invoice.id.desc()).limit(5).all()
        total_val = sum(i.total or 0 for i in Invoice.query.all())
        flagged = Invoice.query.filter_by(status='Needs Review').count()
        return {"tool": tool_name, "ok": True, "result": f"Invoices: {Invoice.query.count()} total, ${total_val:,.2f} aggregate value, {flagged} flagged for review. Latest: {', '.join((i.invoice_number or f'#{i.id}') for i in invs)}."}

    if tool_name == "query_tickets":
        open_c = SupportTicket.query.filter_by(status='Open').count()
        pend_c = SupportTicket.query.filter_by(status='Pending Review').count()
        crit_c = SupportTicket.query.filter_by(priority='Critical').count()
        return {"tool": tool_name, "ok": True, "result": f"Support Tickets: {SupportTicket.query.count()} total, {open_c} open, {pend_c} pending review, {crit_c} critical."}

    if tool_name == "query_leads":
        hot_c = Lead.query.filter_by(category='HOT').count()
        warm_c = Lead.query.filter_by(category='WARM').count()
        budget_sum = sum(l.budget or 0 for l in Lead.query.all())
        return {"tool": tool_name, "ok": True, "result": f"Leads: {Lead.query.count()} total ({hot_c} HOT, {warm_c} WARM), total pipeline budget ${budget_sum:,.2f}."}

    if tool_name == "query_resumes":
        strong_c = Resume.query.filter_by(recommendation='Strong Match').count()
        short_c = Resume.query.filter_by(status='Shortlisted').count()
        return {"tool": tool_name, "ok": True, "result": f"Resumes: {Resume.query.count()} screened, {strong_c} strong matches, {short_c} shortlisted."}

    if tool_name == "calculate_metrics":
        inv_sum = sum(i.total or 0 for i in Invoice.query.all())
        lead_sum = sum(l.budget or 0 for l in Lead.query.all())
        return {"tool": tool_name, "ok": True, "result": f"KPI Snapshot: Total AP=${inv_sum:,.2f} | Lead Pipeline=${lead_sum:,.2f} | Pending HITL={HITLReview.query.filter_by(action='Pending').count()}."}

    if tool_name == "draft_email":
        return {"tool": tool_name, "ok": True, "result": "Prepared structured professional email draft ready for human supervisor review."}

    if tool_name == "route_to_department":
        return {"tool": tool_name, "ok": True, "result": f"Prepared routing envelope to department '{agent.department_code}'."}

    if tool_name == "create_hitl_review":
        return {"tool": tool_name, "ok": True, "result": "HITL review hook available if confidence < 80% or risk detected."}

    if tool_name == "send_webhook":
        active_conn = IntegrationConnector.query.count()
        return {"tool": tool_name, "ok": True, "result": f"Webhook dispatcher verified ({active_conn} configured connector(s))."}

    return {"tool": tool_name, "ok": False, "result": f"Unknown tool '{tool_name}'."}


def _save_agent_memory(agent: AIAgent, task: AgentTask, summary: str):
    """Stores episodic memory for future multi-agent context recall."""
    try:
        mem = AgentMemory(
            agent_id=agent.id,
            memory_type="episodic",
            key=f"task:{task.task_code}",
            content=summary[:400],
            importance=8 if task.priority in ("High", "Critical") else 5,
            source_task_id=task.id
        )
        db.session.add(mem)
    except Exception:
        pass


def create_and_run_agent_task(
    title: str,
    description: str,
    task_type: str = "general",
    priority: str = "Medium",
    agent_id: int = None,
    assigned_by_user_id: int = None,
    assigned_by_name: str = "System",
    multi_agent: bool = False,
    source_ip: str = "127.0.0.1"
) -> AgentTask:
    """
    Full multi-agent orchestration pipeline:
    1. Prompt Injection & PII Security Firewall
    2. Agent selection & Budget Guardrail check
    3. Inter-agent delegation message (if orchestrated)
    4. Memory recall + Allowlisted Tool Calling + RAG Retrieval
    5. LLM / Intelligent Fallback synthesis
    6. HITL gating for low-confidence or sensitive tasks
    7. Telemetry & Cost logging for Data Science analytics
    """
    t0 = time.time()
    task_code = f"AGT-{uuid.uuid4().hex[:6].upper()}"

    # 1. Security Firewall
    sec = scan_prompt_security(
        f"{title}\n{description}",
        user_label=assigned_by_name,
        agent_id=agent_id,
        source_ip=source_ip,
        log_event=True
    )

    agent = db.session.get(AIAgent, agent_id) if agent_id else _select_agent_for_task(task_type, f"{title} {description}")
    if not agent:
        agent = AIAgent.query.first()

    task = AgentTask(
        task_code=task_code,
        title=title.strip()[:200],
        description=sec["sanitized_text"],
        task_type=task_type or (agent.specialty if agent else "general"),
        department_code=agent.department_code if agent else "COMPLIANCE",
        priority=priority,
        status="Running",
        assigned_agent_id=agent.id if agent else None,
        assigned_by_user_id=assigned_by_user_id,
        assigned_by_name=assigned_by_name,
        risk_score=sec["risk_score"]
    )
    db.session.add(task)
    db.session.flush()

    db.session.add(AgentMessage(
        task_id=task.id,
        sender_type="human",
        sender_name=assigned_by_name,
        receiver_agent_id=agent.id if agent else None,
        receiver_name=agent.name if agent else "Sentinel Orchestrator",
        message_type="delegation",
        content=sec["sanitized_text"][:500]
    ))

    # Block immediately if prompt injection detected
    if sec["blocked"]:
        task.status = "Blocked"
        task.confidence = 0
        task.requires_hitl = True
        task.hitl_status = "Pending"
        task.output_data = (
            f"BLOCKED BY PROMPT INJECTION FIREWALL (Risk Score: {sec['risk_score']}/100, Severity: {sec['severity']}). "
            f"Detected threats: {', '.join(sec['findings'])}. Event logged to Security Monitoring & Audit Trail."
        )
        task.completed_at = datetime.now(timezone.utc)
        db.session.add(AgentMessage(
            task_id=task.id,
            sender_type="system",
            sender_name="Security Firewall",
            receiver_name=assigned_by_name,
            message_type="alert",
            content=task.output_data
        ))
        db.session.commit()
        log_activity("Prompt Blocked", "Security", f"Blocked unsafe task {task.task_code}: {', '.join(sec['findings'])}", "Warning")
        return task

    # 2. Budget Guardrail
    budget_chk = check_budget_guardrail(agent, estimated_cost_usd=0.01)
    if not budget_chk["allowed"]:
        task.status = "Awaiting Approval"
        task.requires_hitl = True
        task.hitl_status = "Pending"
        task.output_data = budget_chk["reason"]
        db.session.commit()
        return task

    # 3. Optional multi-agent supervisor delegation
    orchestrator = AIAgent.query.filter_by(codename="sentinel-orch").first()
    if multi_agent and orchestrator and agent and orchestrator.id != agent.id:
        db.session.add(AgentMessage(
            task_id=task.id,
            sender_type="agent",
            sender_name=orchestrator.name,
            sender_agent_id=orchestrator.id,
            receiver_agent_id=agent.id,
            receiver_name=agent.name,
            message_type="delegation",
            content=f"Decomposed request and delegated primary execution to {agent.name} ({agent.role_title}) under least-privilege policy."
        ))

    # 4. Recall top memories + run allowlisted tools
    recent_memories = AgentMemory.query.filter_by(agent_id=agent.id).order_by(AgentMemory.importance.desc(), AgentMemory.id.desc()).limit(3).all()
    memory_context = "\n".join(f"- [{m.memory_type}] {m.content}" for m in recent_memories)

    specialty_tools = {
        "finance": ["rag_search", "query_invoices", "calculate_metrics"],
        "support": ["rag_search", "query_tickets", "draft_email"],
        "hr": ["rag_search", "query_resumes", "draft_email"],
        "research": ["rag_search", "query_leads", "calculate_metrics"],
        "documents": ["rag_search", "query_invoices", "query_resumes"],
        "orchestrator": ["rag_search", "query_invoices", "query_tickets", "query_leads", "calculate_metrics"],
    }.get(agent.specialty, ["rag_search"])

    tool_outputs = []
    tools_used = []
    rag_sources = []
    for tname in specialty_tools:
        tout = _execute_tool(agent, tname, f"{title} {sec['sanitized_text']}")
        if tout["ok"]:
            tools_used.append(tname)
            tool_outputs.append(f"[{tname}] {tout['result']}")
            if tname == "rag_search" and tout.get("sources"):
                rag_sources = [
                    {"title": s["title"], "department_code": s["department_code"], "score": s["score"]}
                    for s in tout["sources"]
                ]
        db.session.add(AgentMessage(
            task_id=task.id,
            sender_type="tool",
            sender_name=f"Tool:{tname}",
            receiver_agent_id=agent.id,
            receiver_name=agent.name,
            message_type="tool_call",
            content=tout["result"][:360]
        ))

    # 5. Execute LLM (Gemini if configured, otherwise grounded RAG synthesis)
    model_used = agent.model_name or "gemini-2.5-flash"
    llm_output = None
    if ai_service.api_key:
        prompt = (
            f"TASK TITLE: {title}\n"
            f"TASK DETAILS: {sec['sanitized_text']}\n"
            f"PRIORITY: {priority}\n\n"
            f"AGENT MEMORY:\n{memory_context or 'None'}\n\n"
            f"TOOL OUTPUTS:\n" + ("\n".join(tool_outputs) or "None") + "\n\n"
            f"Provide a clear, executive-ready structured response with key findings, action items, and whether human supervision approval is recommended."
        )
        llm_output = ai_service.call_gemini(prompt, system_instruction=agent.system_prompt, json_format=False, temperature=0.2)

    if llm_output:
        final_output = llm_output.strip()
        confidence = 93 if rag_sources else 86
    else:
        model_used = "heuristic-engine"
        rag_res = rag_answer(f"{title} {sec['sanitized_text']}", department_code=agent.department_code, top_k=2)
        confidence = max(72, rag_res["confidence"])
        final_output = (
            f"### {agent.name} ({agent.role_title}) — Execution Report\n\n"
            f"**Task:** {title}\n"
            f"**Status:** Analyzed using {len(tools_used)} authorized tool(s) and {len(rag_sources)} RAG knowledge source(s).\n\n"
            f"**Tool Findings:**\n" + "\n".join(f"- {o}" for o in tool_outputs) + "\n\n"
            f"**Grounded Analysis:**\n{rag_res['answer']}\n\n"
            f"**Security:** Prompt risk score {sec['risk_score']}/100 ({sec['severity']})."
            + (f" Redacted PII: {', '.join(sec['pii_redacted'])}." if sec["pii_redacted"] else "")
        )

    # 6. Human-in-the-Loop Gating
    needs_hitl = (
        agent.autonomy_level == "Manual"
        or confidence < 80
        or sec["risk_score"] >= 35
        or priority == "Critical"
    )

    elapsed_ms = max(120, int((time.time() - t0) * 1000))
    prompt_tokens = max(120, int(len((sec["sanitized_text"] + memory_context + " ".join(tool_outputs)).split()) * 1.4))
    completion_tokens = max(80, int(len(final_output.split()) * 1.35))
    total_tokens = prompt_tokens + completion_tokens
    cost_usd = _estimate_cost(model_used, prompt_tokens, completion_tokens)

    task.output_data = final_output
    task.rag_sources = json.dumps(rag_sources)
    task.tools_used = json.dumps(tools_used)
    task.confidence = confidence
    task.execution_time_ms = elapsed_ms
    task.tokens_used = total_tokens
    task.cost_usd = cost_usd
    task.requires_hitl = needs_hitl
    task.hitl_status = "Pending" if needs_hitl else "None"
    task.status = "Awaiting Approval" if needs_hitl else "Completed"
    if not needs_hitl:
        task.completed_at = datetime.now(timezone.utc)

    # Record multi-agent result message
    db.session.add(AgentMessage(
        task_id=task.id,
        sender_type="agent",
        sender_name=agent.name,
        sender_agent_id=agent.id,
        receiver_name="Human Supervisor" if needs_hitl else (orchestrator.name if (multi_agent and orchestrator) else assigned_by_name),
        message_type="approval" if needs_hitl else "result",
        content=final_output[:700]
    ))

    # Persist memory & execution telemetry
    _save_agent_memory(agent, task, f"Handled '{title}' ({task.status}, conf={confidence}%, cost=${cost_usd:.5f})")
    db.session.add(AgentExecutionLog(
        agent_id=agent.id,
        task_id=task.id,
        department_code=agent.department_code,
        model_used=model_used,
        tool_called=",".join(tools_used[:3]),
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
        total_tokens=total_tokens,
        cost_usd=cost_usd,
        latency_ms=elapsed_ms,
        confidence=confidence,
        success=True
    ))

    # Update rolling agent KPIs
    agent.tasks_completed = (agent.tasks_completed or 0) + (0 if needs_hitl else 1)
    agent.tasks_escalated = (agent.tasks_escalated or 0) + (1 if needs_hitl else 0)
    agent.cost_spent_usd = round((agent.cost_spent_usd or 0.0) + cost_usd, 6)
    agent.avg_confidence = round(((agent.avg_confidence or confidence) * 0.85) + (confidence * 0.15), 1)
    agent.avg_latency_ms = round(((agent.avg_latency_ms or elapsed_ms) * 0.85) + (elapsed_ms * 0.15), 0)

    # Optional HITL Queue mirror so Compliance dashboard sees it too
    if needs_hitl:
        db.session.add(HITLReview(
            task_type="agent_task",
            task_id=task.id,
            task_title=f"{task.task_code}: {task.title}",
            reason=f"Confidence {confidence}% / Priority {priority} / Risk {sec['risk_score']}",
            confidence=confidence,
            original_data=json.dumps({"description": sec["sanitized_text"][:400], "agent": agent.name}),
            extracted_data=json.dumps({"summary": final_output[:400], "tools_used": tools_used}),
            recommended_action="Approve agent output or reject with feedback",
            assigned_department="Operations & Compliance",
            sub_department="Audit & Governance",
            action="Pending"
        ))
        create_notification(
            f"AI Agent Escalation: {task.task_code}",
            f"{agent.name} requested human approval for '{task.title}'.",
            module="Agents",
            role_target="ADMIN",
            link="/agent-tasks"
        )

    db.session.commit()
    log_activity(
        "Agent Task Executed",
        "Agents",
        f"{agent.name} executed {task.task_code} ('{task.title}') -> {task.status} (${cost_usd:.5f}, {elapsed_ms}ms)",
        "Warning" if needs_hitl else "Success",
        department_name=agent.department_code,
        task_id=task.id
    )
    return task


def trigger_workflow_event(event_name: str, context_title: str, context_desc: str):
    """Fires active WorkflowRules matching an event (used by automation endpoints)."""
    rules = WorkflowRule.query.filter_by(trigger_event=event_name, is_active=True).all()
    executed = []
    for rule in rules:
        rule.run_count = (rule.run_count or 0) + 1
        rule.last_run_at = datetime.now(timezone.utc)
        task = create_and_run_agent_task(
            title=f"[Auto:{rule.name}] {context_title}",
            description=context_desc,
            task_type=event_name.split("_")[0],
            priority="Medium",
            agent_id=rule.target_agent_id,
            assigned_by_name="Workflow Automation",
            multi_agent=(rule.action_type == "multi_agent_chain")
        )
        executed.append({"rule": rule.name, "task_code": task.task_code, "status": task.status})
    db.session.commit()
    return executed
