import csv
import io
from flask import Blueprint, render_template, request, jsonify, Response
from models.models import db, SecurityEvent, PenTestRun, ActivityLog, AIAgent
from services.security_service import scan_prompt_security, run_automated_pentest, get_governance_documentation
from utils.helpers import login_required, admin_required, get_current_user

security_bp = Blueprint('security', __name__)


@security_bp.route('/security')
@login_required
def security_center():
    events = SecurityEvent.query.order_by(SecurityEvent.created_at.desc()).limit(50).all()
    pentests = PenTestRun.query.order_by(PenTestRun.created_at.desc()).limit(5).all()
    latest_pentest = pentests[0].to_dict() if pentests else None

    total_events = SecurityEvent.query.count()
    blocked_events = SecurityEvent.query.filter_by(blocked=True).count()
    high_critical = SecurityEvent.query.filter(SecurityEvent.severity.in_(['High', 'Critical'])).count()
    agents = AIAgent.query.order_by(AIAgent.name.asc()).all()

    stats = {
        'total_events': total_events,
        'blocked_events': blocked_events,
        'high_critical': high_critical,
        'pentest_pass_rate': round((latest_pentest['passed'] / max(1, latest_pentest['total_tests'])) * 100, 1) if latest_pentest else 100.0,
        'risk_rating': latest_pentest['risk_rating'] if latest_pentest else 'Low'
    }
    return render_template('security/center.html', events=events, latest_pentest=latest_pentest, pentests=pentests, stats=stats, agents=agents)


@security_bp.route('/security/governance')
@login_required
def governance_docs():
    gov = get_governance_documentation()
    agents = AIAgent.query.order_by(AIAgent.name.asc()).all()
    return render_template('security/governance.html', governance=gov, agents=agents)


@security_bp.route('/api/security/scan', methods=['POST'])
@login_required
def api_scan_prompt():
    data = request.get_json(silent=True) or {}
    text = (data.get('text') or '').strip()
    user = get_current_user()
    res = scan_prompt_security(
        text,
        user_label=user.name if user else 'User',
        source_ip=request.remote_addr or '127.0.0.1',
        log_event=bool(data.get('log_event', True))
    )
    return jsonify({'success': True, **res})


@security_bp.route('/api/security/pentest', methods=['POST'])
@login_required
def api_run_pentest():
    user = get_current_user()
    result = run_automated_pentest(run_by=user.name if user else 'Admin')
    return jsonify({'success': True, 'run': result})


@security_bp.route('/api/security/events', methods=['GET'])
@login_required
def api_security_events():
    events = SecurityEvent.query.order_by(SecurityEvent.created_at.desc()).limit(100).all()
    return jsonify({'success': True, 'events': [e.to_dict() for e in events]})


@security_bp.route('/api/security/audit/csv', methods=['GET'])
@login_required
def api_export_audit_csv():
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(['Timestamp', 'Event Type', 'Severity', 'Risk Score', 'Blocked', 'Source User', 'Source IP', 'Details'])
    for ev in SecurityEvent.query.order_by(SecurityEvent.created_at.desc()).all():
        writer.writerow([
            ev.created_at.strftime('%Y-%m-%d %H:%M:%S') if ev.created_at else '',
            ev.event_type, ev.severity, ev.risk_score, ev.blocked,
            ev.source_user, ev.source_ip, ev.details or ''
        ])
    output.seek(0)
    return Response(
        output.getvalue(),
        mimetype='text/csv',
        headers={'Content-Disposition': 'attachment; filename=smartbiz_security_audit.csv'}
    )
