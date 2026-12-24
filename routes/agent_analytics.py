import csv
import io
from collections import defaultdict
from flask import Blueprint, render_template, jsonify, Response
from models.models import AIAgent, AgentTask, AgentExecutionLog, HITLReview
from utils.helpers import login_required

agent_analytics_bp = Blueprint('agent_analytics', __name__)

HOURLY_HUMAN_RATE_USD = 42.0
EST_MANUAL_MINUTES_PER_TASK = 18.0


def _compute_agent_analytics():
    agents = AIAgent.query.order_by(AIAgent.tasks_completed.desc()).all()
    tasks = AgentTask.query.all()
    logs = AgentExecutionLog.query.all()

    total_tasks_historical = sum(a.tasks_completed or 0 for a in agents)
    total_escalated = sum(a.tasks_escalated or 0 for a in agents)
    total_cost_usd = round(sum(a.cost_spent_usd or 0 for a in agents), 4)
    total_tokens = sum(l.total_tokens or 0 for l in logs)

    est_hours_saved = round((total_tasks_historical * EST_MANUAL_MINUTES_PER_TASK) / 60.0, 1)
    est_labor_savings_usd = round(est_hours_saved * HOURLY_HUMAN_RATE_USD, 2)
    net_savings_usd = round(est_labor_savings_usd - total_cost_usd, 2)
    roi_pct = round((net_savings_usd / max(0.01, total_cost_usd)) * 100, 0) if total_cost_usd > 0 else 0

    completion_rate = round(
        (total_tasks_historical / max(1, total_tasks_historical + total_escalated)) * 100, 1
    )
    avg_latency_ms = round(sum(a.avg_latency_ms or 0 for a in agents) / max(1, len(agents)), 0)
    avg_confidence = round(sum(a.avg_confidence or 0 for a in agents) / max(1, len(agents)), 1)
    cost_per_task = round(total_cost_usd / max(1, total_tasks_historical), 4)

    # Cost by department
    dept_costs = defaultdict(float)
    dept_tokens = defaultdict(int)
    for a in agents:
        dept_costs[a.department_code] += (a.cost_spent_usd or 0.0)
    for l in logs:
        dept_tokens[l.department_code] += (l.total_tokens or 0)

    # Daily trend from execution logs
    day_cost = defaultdict(float)
    day_latency = defaultdict(list)
    for l in logs:
        if l.created_at:
            key = l.created_at.strftime('%m-%d')
            day_cost[key] += (l.cost_usd or 0.0)
            day_latency[key].append(l.latency_ms or 0)
    trend_labels = sorted(day_cost.keys())
    trend_costs = [round(day_cost[k], 5) for k in trend_labels]
    trend_latency = [round(sum(day_latency[k]) / max(1, len(day_latency[k])), 0) for k in trend_labels]

    return {
        'agents': [a.to_dict() for a in agents],
        'kpis': {
            'total_tasks': total_tasks_historical,
            'total_live_tasks': len(tasks),
            'total_escalated': total_escalated,
            'completion_rate': completion_rate,
            'avg_latency_ms': avg_latency_ms,
            'avg_confidence': avg_confidence,
            'total_tokens': total_tokens,
            'total_cost_usd': total_cost_usd,
            'cost_per_task_usd': cost_per_task,
            'hours_saved': est_hours_saved,
            'labor_savings_usd': est_labor_savings_usd,
            'net_savings_usd': net_savings_usd,
            'roi_pct': roi_pct,
        },
        'charts': {
            'agent_labels': [a.name for a in agents],
            'agent_tasks': [a.tasks_completed or 0 for a in agents],
            'agent_costs': [round(a.cost_spent_usd or 0, 4) for a in agents],
            'agent_success': [round(a.success_rate or 0, 1) for a in agents],
            'agent_latency': [round(a.avg_latency_ms or 0, 0) for a in agents],
            'dept_labels': list(dept_costs.keys()),
            'dept_costs': [round(v, 4) for v in dept_costs.values()],
            'trend_labels': trend_labels,
            'trend_costs': trend_costs,
            'trend_latency': trend_latency,
        }
    }


@agent_analytics_bp.route('/analytics/agents')
@login_required
def agent_performance():
    summary = _compute_agent_analytics()
    return render_template('analytics_agents.html', summary=summary)


@agent_analytics_bp.route('/api/analytics/agents/data')
@login_required
def api_agent_analytics_data():
    return jsonify({'success': True, **_compute_agent_analytics()})


@agent_analytics_bp.route('/api/analytics/agents/report/csv')
@login_required
def api_productivity_report_csv():
    summary = _compute_agent_analytics()
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(['Agent Name', 'Codename', 'Department', 'Model', 'Status', 'Tasks Completed', 'Escalated', 'Success Rate (%)', 'Avg Confidence (%)', 'Avg Latency (ms)', 'Cost Spent (USD)', 'Daily Budget (USD)'])
    for a in summary['agents']:
        writer.writerow([
            a['name'], a['codename'], a['department_code'], a['model_name'], a['status'],
            a['tasks_completed'], a['tasks_escalated'], a['success_rate'], a['avg_confidence'],
            a['avg_latency_ms'], a['cost_spent_usd'], a['daily_budget_usd']
        ])
    writer.writerow([])
    writer.writerow(['Executive KPI Summary'])
    for k, v in summary['kpis'].items():
        writer.writerow([k, v])
    output.seek(0)
    return Response(
        output.getvalue(),
        mimetype='text/csv',
        headers={'Content-Disposition': 'attachment; filename=smartbiz_ai_productivity_report.csv'}
    )
