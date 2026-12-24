from datetime import datetime, timezone
import json
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash

db = SQLAlchemy()

def utc_now():
    return datetime.now(timezone.utc)

class Department(db.Model):
    __tablename__ = 'departments'
    
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False, unique=True)
    code = db.Column(db.String(50), nullable=False, unique=True, index=True)  # FINANCE, HR, SALES, SUPPORT, COMPLIANCE
    description = db.Column(db.Text, nullable=True)
    icon = db.Column(db.String(50), default='bi-folder')
    color = db.Column(db.String(50), default='primary')
    created_at = db.Column(db.DateTime, default=utc_now)

    sub_departments = db.relationship('SubDepartment', backref='department', lazy=True, cascade="all, delete-orphan")
    users = db.relationship('User', backref='department_rel', lazy=True, foreign_keys='User.department_id')

    def to_dict(self):
        return {
            'id': self.id,
            'name': self.name,
            'code': self.code,
            'description': self.description or '',
            'icon': self.icon,
            'color': self.color,
            'sub_departments': [sd.to_dict() for sd in self.sub_departments],
            'user_count': len(self.users),
            'created_at': self.created_at.strftime('%Y-%m-%d') if self.created_at else ''
        }


class SubDepartment(db.Model):
    __tablename__ = 'sub_departments'
    
    id = db.Column(db.Integer, primary_key=True)
    department_id = db.Column(db.Integer, db.ForeignKey('departments.id'), nullable=False, index=True)
    name = db.Column(db.String(120), nullable=False)
    code = db.Column(db.String(50), nullable=False, index=True)
    description = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, default=utc_now)

    users = db.relationship('User', backref='sub_department_rel', lazy=True, foreign_keys='User.sub_department_id')

    def to_dict(self):
        return {
            'id': self.id,
            'department_id': self.department_id,
            'name': self.name,
            'code': self.code,
            'description': self.description or '',
            'created_at': self.created_at.strftime('%Y-%m-%d') if self.created_at else ''
        }


class User(db.Model):
    __tablename__ = 'users'
    
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(256), nullable=False)
    role = db.Column(db.String(50), nullable=False, default='ADMIN')  # ADMIN, FINANCE, HR, SALES, SUPPORT, COMPLIANCE
    
    department_id = db.Column(db.Integer, db.ForeignKey('departments.id'), nullable=True, index=True)
    sub_department_id = db.Column(db.Integer, db.ForeignKey('sub_departments.id'), nullable=True, index=True)
    
    is_active = db.Column(db.Boolean, default=True)
    avatar = db.Column(db.String(255), nullable=True)
    created_at = db.Column(db.DateTime, default=utc_now)

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

    @property
    def department_name(self):
        if self.department_rel:
            return self.department_rel.name
        if self.role and self.role.upper() == 'ADMIN':
            return 'Global Administration'
        return 'Unassigned'

    @property
    def department_code(self):
        if self.department_rel:
            return self.department_rel.code
        if self.role and self.role.upper() == 'ADMIN':
            return 'ADMIN'
        return 'NONE'

    @property
    def sub_department_name(self):
        if self.sub_department_rel:
            return self.sub_department_rel.name
        return 'General'

    def to_dict(self):
        return {
            'id': self.id,
            'name': self.name,
            'email': self.email,
            'role': self.role.upper(),
            'department_id': self.department_id,
            'department_name': self.department_name,
            'department_code': self.department_code,
            'sub_department_id': self.sub_department_id,
            'sub_department_name': self.sub_department_name,
            'is_active': self.is_active,
            'created_at': self.created_at.strftime('%Y-%m-%d %H:%M') if self.created_at else ''
        }



class Invoice(db.Model):
    __tablename__ = 'invoices'
    
    id = db.Column(db.Integer, primary_key=True)
    invoice_number = db.Column(db.String(100), nullable=True, index=True)
    vendor = db.Column(db.String(200), nullable=True)
    customer_name = db.Column(db.String(200), nullable=True)
    invoice_date = db.Column(db.String(50), nullable=True)
    due_date = db.Column(db.String(50), nullable=True)
    
    subtotal = db.Column(db.Float, default=0.0)
    tax = db.Column(db.Float, default=0.0)
    total = db.Column(db.Float, default=0.0)
    currency = db.Column(db.String(20), default='USD')
    payment_info = db.Column(db.String(255), nullable=True)
    
    file_path = db.Column(db.String(500), nullable=True)
    file_name = db.Column(db.String(255), nullable=True)
    file_type = db.Column(db.String(50), nullable=True)
    raw_text = db.Column(db.Text, nullable=True)
    extracted_data = db.Column(db.Text, nullable=True)  # JSON string
    validation_flags = db.Column(db.Text, nullable=True)  # JSON string of errors/warnings
    
    confidence = db.Column(db.Integer, default=0)  # 0 - 100
    status = db.Column(db.String(50), default='Uploaded')  # Uploaded, Processing, Processed, Needs Review, Approved, Rejected
    assigned_department = db.Column(db.String(100), default='Finance & Accounting')
    sub_department = db.Column(db.String(100), default='Accounts Payable')
    
    created_at = db.Column(db.DateTime, default=utc_now)
    updated_at = db.Column(db.DateTime, default=utc_now, onupdate=datetime.utcnow)

    def get_extracted_json(self):
        if self.extracted_data:
            try:
                return json.loads(self.extracted_data)
            except Exception:
                return {}
        return {}

    def get_validation_json(self):
        if self.validation_flags:
            try:
                return json.loads(self.validation_flags)
            except Exception:
                return []
        return []

    def to_dict(self):
        return {
            'id': self.id,
            'invoice_number': self.invoice_number or 'N/A',
            'vendor': self.vendor or 'Unknown Vendor',
            'customer_name': self.customer_name or 'N/A',
            'invoice_date': self.invoice_date or 'N/A',
            'due_date': self.due_date or 'N/A',
            'subtotal': self.subtotal,
            'tax': self.tax,
            'total': self.total,
            'currency': self.currency or 'USD',
            'payment_info': self.payment_info or '',
            'file_name': self.file_name or '',
            'confidence': self.confidence,
            'status': self.status,
            'assigned_department': self.assigned_department,
            'sub_department': self.sub_department,
            'validation_flags': self.get_validation_json(),
            'extracted_data': self.get_extracted_json(),
            'created_at': self.created_at.strftime('%Y-%m-%d %H:%M') if self.created_at else ''
        }


class ExpenseClaim(db.Model):
    __tablename__ = 'expense_claims'
    
    id = db.Column(db.Integer, primary_key=True)
    claim_number = db.Column(db.String(50), unique=True, nullable=False, index=True)
    employee_name = db.Column(db.String(150), nullable=False)
    employee_email = db.Column(db.String(150), nullable=False)
    department = db.Column(db.String(100), default='Engineering')
    category = db.Column(db.String(100), default='Travel')  # Travel, Meals, Software, Equipment, Office, Other
    amount = db.Column(db.Float, default=0.0)
    currency = db.Column(db.String(20), default='USD')
    description = db.Column(db.Text, nullable=False)
    receipt_file = db.Column(db.String(255), nullable=True)
    
    status = db.Column(db.String(50), default='Pending')  # Pending, Approved, Rejected, Reimbursed
    confidence = db.Column(db.Integer, default=95)
    assigned_department = db.Column(db.String(100), default='Finance & Accounting')
    sub_department = db.Column(db.String(100), default='Payroll & Expenses')
    reviewer_name = db.Column(db.String(120), nullable=True)
    
    created_at = db.Column(db.DateTime, default=utc_now)
    updated_at = db.Column(db.DateTime, default=utc_now, onupdate=datetime.utcnow)

    def to_dict(self):
        return {
            'id': self.id,
            'claim_number': self.claim_number,
            'employee_name': self.employee_name,
            'employee_email': self.employee_email,
            'department': self.department,
            'category': self.category,
            'amount': self.amount,
            'currency': self.currency,
            'description': self.description,
            'receipt_file': self.receipt_file or '',
            'status': self.status,
            'confidence': self.confidence,
            'assigned_department': self.assigned_department,
            'sub_department': self.sub_department,
            'reviewer_name': self.reviewer_name or '',
            'created_at': self.created_at.strftime('%Y-%m-%d %H:%M') if self.created_at else ''
        }


class Lead(db.Model):
    __tablename__ = 'leads'
    
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(150), nullable=False)
    email = db.Column(db.String(150), nullable=False)
    company = db.Column(db.String(200), nullable=True)
    industry = db.Column(db.String(100), nullable=True)
    company_size = db.Column(db.String(50), nullable=True)  # 1-10, 11-50, 51-200, 201-1000, 1000+
    budget = db.Column(db.Float, default=0.0)
    product = db.Column(db.String(150), nullable=True)
    source = db.Column(db.String(100), nullable=True)  # Website, Referral, Inbound, LinkedIn, Event
    previous_interaction = db.Column(db.String(100), nullable=True)  # Demo Requested, Whitepaper Download, Webinar, None
    engagement = db.Column(db.String(50), nullable=True)  # High, Medium, Low
    
    score = db.Column(db.Integer, default=0)  # 0 - 100
    category = db.Column(db.String(50), default='COLD')  # HOT, WARM, COLD
    reason = db.Column(db.Text, nullable=True)  # JSON or bullet points
    recommended_action = db.Column(db.String(255), nullable=True)
    recommended_department = db.Column(db.String(100), default='Sales & Business Development')
    assigned_department = db.Column(db.String(100), default='Sales & Business Development')
    sub_department = db.Column(db.String(100), default='Lead Management')
    
    status = db.Column(db.String(50), default='New')  # New, Contacted, Qualified, In Review, Converted, Disqualified
    confidence = db.Column(db.Integer, default=85)
    
    created_at = db.Column(db.DateTime, default=utc_now)
    updated_at = db.Column(db.DateTime, default=utc_now, onupdate=datetime.utcnow)

    def get_reasons_list(self):
        if not self.reason:
            return []
        try:
            parsed = json.loads(self.reason)
            if isinstance(parsed, list):
                return parsed
        except Exception:
            pass
        return [r.strip() for r in self.reason.split('\n') if r.strip()]


    def to_dict(self):
        return {
            'id': self.id,
            'name': self.name,
            'email': self.email,
            'company': self.company or 'N/A',
            'industry': self.industry or 'N/A',
            'company_size': self.company_size or 'N/A',
            'budget': self.budget,
            'product': self.product or 'N/A',
            'source': self.source or 'Direct',
            'engagement': self.engagement or 'Medium',
            'score': self.score,
            'category': self.category,
            'reasons': self.get_reasons_list(),
            'recommended_action': self.recommended_action or 'Follow up via email',
            'assigned_department': self.assigned_department,
            'sub_department': self.sub_department,
            'status': self.status,
            'confidence': self.confidence,
            'created_at': self.created_at.strftime('%Y-%m-%d %H:%M') if self.created_at else ''
        }


class ContractProposal(db.Model):
    __tablename__ = 'contract_proposals'
    
    id = db.Column(db.Integer, primary_key=True)
    proposal_number = db.Column(db.String(50), unique=True, nullable=False, index=True)
    client_name = db.Column(db.String(200), nullable=False)
    contract_type = db.Column(db.String(100), default='Enterprise SaaS Agreement')
    value = db.Column(db.Float, default=0.0)
    currency = db.Column(db.String(20), default='USD')
    effective_date = db.Column(db.String(50), nullable=True)
    expiration_date = db.Column(db.String(50), nullable=True)
    key_terms = db.Column(db.Text, nullable=True)
    file_name = db.Column(db.String(255), nullable=True)
    file_path = db.Column(db.String(500), nullable=True)
    
    status = db.Column(db.String(50), default='In Review')  # Draft, In Review, Approved, Signed, Rejected
    confidence = db.Column(db.Integer, default=92)
    assigned_department = db.Column(db.String(100), default='Sales & Business Development')
    sub_department = db.Column(db.String(100), default='Contract Operations')
    
    created_at = db.Column(db.DateTime, default=utc_now)
    updated_at = db.Column(db.DateTime, default=utc_now, onupdate=datetime.utcnow)

    def to_dict(self):
        return {
            'id': self.id,
            'proposal_number': self.proposal_number,
            'client_name': self.client_name,
            'contract_type': self.contract_type,
            'value': self.value,
            'currency': self.currency,
            'effective_date': self.effective_date or 'N/A',
            'expiration_date': self.expiration_date or 'N/A',
            'key_terms': self.key_terms or '',
            'file_name': self.file_name or '',
            'status': self.status,
            'confidence': self.confidence,
            'assigned_department': self.assigned_department,
            'sub_department': self.sub_department,
            'created_at': self.created_at.strftime('%Y-%m-%d %H:%M') if self.created_at else ''
        }


class JobDescription(db.Model):
    __tablename__ = 'job_descriptions'
    
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    department = db.Column(db.String(100), default='Engineering')
    experience_required = db.Column(db.String(100), default='3-5 years')
    key_skills = db.Column(db.Text, nullable=True)  # JSON list
    description = db.Column(db.Text, nullable=False)
    is_active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=utc_now)

    def get_skills_list(self):
        if self.key_skills:
            try:
                return json.loads(self.key_skills)
            except Exception:
                return [s.strip() for s in self.key_skills.split(',') if s.strip()]
        return []

    def to_dict(self):
        return {
            'id': self.id,
            'title': self.title,
            'department': self.department,
            'experience_required': self.experience_required,
            'key_skills': self.get_skills_list(),
            'description': self.description,
            'is_active': self.is_active,
            'created_at': self.created_at.strftime('%Y-%m-%d %H:%M') if self.created_at else ''
        }


class Resume(db.Model):
    __tablename__ = 'resumes'
    
    id = db.Column(db.Integer, primary_key=True)
    job_id = db.Column(db.Integer, db.ForeignKey('job_descriptions.id'), nullable=True)
    job = db.relationship('JobDescription', backref=db.backref('resumes', lazy=True))
    
    candidate_name = db.Column(db.String(150), nullable=False)
    email = db.Column(db.String(150), nullable=True)
    phone = db.Column(db.String(50), nullable=True)
    
    skills = db.Column(db.Text, nullable=True)  # JSON list
    experience = db.Column(db.Text, nullable=True)  # Summary / years
    education = db.Column(db.Text, nullable=True)
    certifications = db.Column(db.Text, nullable=True)  # JSON list
    projects = db.Column(db.Text, nullable=True)
    
    file_path = db.Column(db.String(500), nullable=True)
    file_name = db.Column(db.String(255), nullable=True)
    raw_text = db.Column(db.Text, nullable=True)
    
    # AI Comparison Results
    match_score = db.Column(db.Integer, default=0)  # 0 - 100
    skills_match_pct = db.Column(db.Integer, default=0)
    experience_match_pct = db.Column(db.Integer, default=0)
    matching_skills = db.Column(db.Text, nullable=True)  # JSON list
    missing_skills = db.Column(db.Text, nullable=True)   # JSON list
    recommendation = db.Column(db.String(50), default='Review')  # Strong Match, Review, Low Match
    ai_summary = db.Column(db.Text, nullable=True)
    
    status = db.Column(db.String(50), default='Screened')  # Screened, Shortlisted, Interviewing, Rejected, Hired
    confidence = db.Column(db.Integer, default=90)
    assigned_department = db.Column(db.String(100), default='Human Resources (HR)')
    sub_department = db.Column(db.String(100), default='Talent Acquisition')
    
    interview_date = db.Column(db.String(50), nullable=True)
    interview_status = db.Column(db.String(50), default='Not Scheduled')  # Not Scheduled, Scheduled, Completed, Cancelled
    
    created_at = db.Column(db.DateTime, default=utc_now)
    updated_at = db.Column(db.DateTime, default=utc_now, onupdate=datetime.utcnow)

    def get_skills_list(self):
        if self.skills:
            try:
                return json.loads(self.skills)
            except Exception:
                return [s.strip() for s in self.skills.split(',') if s.strip()]
        return []

    def get_matching_skills(self):
        if self.matching_skills:
            try:
                return json.loads(self.matching_skills)
            except Exception:
                return [s.strip() for s in self.matching_skills.split(',') if s.strip()]
        return []

    def get_missing_skills(self):
        if self.missing_skills:
            try:
                return json.loads(self.missing_skills)
            except Exception:
                return [s.strip() for s in self.missing_skills.split(',') if s.strip()]
        return []

    def to_dict(self):
        return {
            'id': self.id,
            'job_id': self.job_id,
            'job_title': self.job.title if self.job else 'General Application',
            'candidate_name': self.candidate_name,
            'email': self.email or 'N/A',
            'phone': self.phone or 'N/A',
            'skills': self.get_skills_list(),
            'experience': self.experience or 'Not specified',
            'education': self.education or 'Not specified',
            'match_score': self.match_score,
            'skills_match_pct': self.skills_match_pct,
            'experience_match_pct': self.experience_match_pct,
            'matching_skills': self.get_matching_skills(),
            'missing_skills': self.get_missing_skills(),
            'recommendation': self.recommendation,
            'ai_summary': self.ai_summary or '',
            'status': self.status,
            'interview_date': self.interview_date or '',
            'interview_status': self.interview_status or 'Not Scheduled',
            'assigned_department': self.assigned_department,
            'sub_department': self.sub_department,
            'file_name': self.file_name or '',
            'confidence': self.confidence,
            'created_at': self.created_at.strftime('%Y-%m-%d %H:%M') if self.created_at else ''
        }


class EmployeeDocument(db.Model):
    __tablename__ = 'employee_documents'
    
    id = db.Column(db.Integer, primary_key=True)
    employee_name = db.Column(db.String(150), nullable=False)
    employee_email = db.Column(db.String(150), nullable=False)
    document_type = db.Column(db.String(100), nullable=False)  # ID Verification, Tax Form W-4, NDA, Offer Letter, Degree Verification
    file_name = db.Column(db.String(255), nullable=True)
    file_path = db.Column(db.String(500), nullable=True)
    
    verification_status = db.Column(db.String(50), default='Verified')  # Pending, Verified, Flagged
    compliance_notes = db.Column(db.Text, nullable=True)
    confidence = db.Column(db.Integer, default=95)
    assigned_department = db.Column(db.String(100), default='Human Resources (HR)')
    sub_department = db.Column(db.String(100), default='Onboarding & Offboarding')
    
    created_at = db.Column(db.DateTime, default=utc_now)

    def to_dict(self):
        return {
            'id': self.id,
            'employee_name': self.employee_name,
            'employee_email': self.employee_email,
            'document_type': self.document_type,
            'file_name': self.file_name or '',
            'verification_status': self.verification_status,
            'compliance_notes': self.compliance_notes or '',
            'confidence': self.confidence,
            'assigned_department': self.assigned_department,
            'sub_department': self.sub_department,
            'created_at': self.created_at.strftime('%Y-%m-%d %H:%M') if self.created_at else ''
        }



class SupportTicket(db.Model):
    __tablename__ = 'support_tickets'
    
    id = db.Column(db.Integer, primary_key=True)
    ticket_number = db.Column(db.String(50), unique=True, nullable=False, index=True)
    customer_name = db.Column(db.String(150), nullable=False)
    email = db.Column(db.String(150), nullable=False)
    subject = db.Column(db.String(255), nullable=False)
    description = db.Column(db.Text, nullable=False)
    
    # AI Classification
    category = db.Column(db.String(50), default='General')  # Billing, Technical, Account, Product, General, Other
    priority = db.Column(db.String(50), default='Medium')   # Low, Medium, High, Critical
    sentiment = db.Column(db.String(50), default='Neutral') # Positive, Neutral, Negative
    department = db.Column(db.String(100), default='Customer Support & Service')
    sub_department = db.Column(db.String(100), default='Ticket Operations')
    
    # Cross-department Routing
    routed_department = db.Column(db.String(100), nullable=True)
    routed_sub_department = db.Column(db.String(100), nullable=True)
    routing_status = db.Column(db.String(50), default='Internal')  # Internal, Routed to Finance & Accounting, Routed to Sales, etc.
    
    # AI Response
    ai_response = db.Column(db.Text, nullable=True)
    ai_response_status = db.Column(db.String(50), default='Generated')  # Generated, Edited, Approved, Sent, Rejected
    ai_reasoning = db.Column(db.Text, nullable=True)
    faq_match = db.Column(db.String(255), nullable=True)
    
    status = db.Column(db.String(50), default='Open')  # Open, In Progress, Pending Review, Resolved, Closed
    confidence = db.Column(db.Integer, default=85)
    
    created_at = db.Column(db.DateTime, default=utc_now)
    updated_at = db.Column(db.DateTime, default=utc_now, onupdate=datetime.utcnow)

    def to_dict(self):
        return {
            'id': self.id,
            'ticket_number': self.ticket_number,
            'customer_name': self.customer_name,
            'email': self.email,
            'subject': self.subject,
            'description': self.description,
            'category': self.category,
            'priority': self.priority,
            'sentiment': self.sentiment,
            'department': self.department,
            'sub_department': self.sub_department,
            'routed_department': self.routed_department or '',
            'routed_sub_department': self.routed_sub_department or '',
            'routing_status': self.routing_status,
            'ai_response': self.ai_response or '',
            'ai_response_status': self.ai_response_status,
            'faq_match': self.faq_match or '',
            'status': self.status,
            'confidence': self.confidence,
            'created_at': self.created_at.strftime('%Y-%m-%d %H:%M') if self.created_at else ''
        }


class FAQArticle(db.Model):
    __tablename__ = 'faq_articles'
    
    id = db.Column(db.Integer, primary_key=True)
    question = db.Column(db.String(255), nullable=False)
    category = db.Column(db.String(100), default='General')
    answer = db.Column(db.Text, nullable=False)
    keywords = db.Column(db.String(255), nullable=True)
    usage_count = db.Column(db.Integer, default=0)
    is_active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=utc_now)

    def to_dict(self):
        return {
            'id': self.id,
            'question': self.question,
            'category': self.category,
            'answer': self.answer,
            'keywords': self.keywords or '',
            'usage_count': self.usage_count,
            'is_active': self.is_active,
            'created_at': self.created_at.strftime('%Y-%m-%d') if self.created_at else ''
        }


class HITLReview(db.Model):
    __tablename__ = 'hitl_reviews'
    
    id = db.Column(db.Integer, primary_key=True)
    task_type = db.Column(db.String(50), nullable=False)  # invoice, lead, resume, ticket, expense, contract
    task_id = db.Column(db.Integer, nullable=False)
    task_title = db.Column(db.String(255), nullable=True)
    
    reason = db.Column(db.Text, nullable=False)  # Reason why it triggered HITL
    confidence = db.Column(db.Integer, default=50)
    original_data = db.Column(db.Text, nullable=True)  # JSON
    extracted_data = db.Column(db.Text, nullable=True) # JSON
    recommended_action = db.Column(db.String(255), nullable=True)
    
    # Review outcome
    reviewer_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    reviewer = db.relationship('User', backref=db.backref('hitl_reviews', lazy=True))
    reviewer_name = db.Column(db.String(120), nullable=True)
    
    action = db.Column(db.String(50), default='Pending')  # Pending, Approved, Rejected, Edited, Reassigned
    comment = db.Column(db.Text, nullable=True)
    changes_made = db.Column(db.Text, nullable=True)  # JSON diff
    assigned_department = db.Column(db.String(100), default='Operations & Compliance')
    sub_department = db.Column(db.String(100), default='Audit & Governance')
    
    created_at = db.Column(db.DateTime, default=utc_now)
    completed_at = db.Column(db.DateTime, nullable=True)

    def get_original_json(self):
        if self.original_data:
            try:
                return json.loads(self.original_data)
            except Exception:
                return {}
        return {}

    def get_extracted_json(self):
        if self.extracted_data:
            try:
                return json.loads(self.extracted_data)
            except Exception:
                return {}
        return {}

    def to_dict(self):
        return {
            'id': self.id,
            'task_type': self.task_type,
            'task_id': self.task_id,
            'task_title': self.task_title or f"{self.task_type.capitalize()} #{self.task_id}",
            'reason': self.reason,
            'confidence': self.confidence,
            'original_data': self.get_original_json(),
            'extracted_data': self.get_extracted_json(),
            'recommended_action': self.recommended_action or 'Verify details and approve/reject',
            'reviewer_id': self.reviewer_id,
            'reviewer_name': self.reviewer_name or 'Unassigned',
            'action': self.action,
            'comment': self.comment or '',
            'assigned_department': self.assigned_department,
            'sub_department': self.sub_department,
            'created_at': self.created_at.strftime('%Y-%m-%d %H:%M') if self.created_at else '',
            'completed_at': self.completed_at.strftime('%Y-%m-%d %H:%M') if self.completed_at else None
        }


class ActivityLog(db.Model):
    __tablename__ = 'activity_logs'
    
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    user = db.relationship('User', backref=db.backref('activity_logs', lazy=True))
    user_name = db.Column(db.String(120), default='System')
    role = db.Column(db.String(50), default='SYSTEM')
    
    department_id = db.Column(db.Integer, nullable=True)
    sub_department_id = db.Column(db.Integer, nullable=True)
    department_name = db.Column(db.String(100), default='Global')
    task_id = db.Column(db.Integer, nullable=True)
    
    action = db.Column(db.String(100), nullable=False)  # Login, Upload, AI Classification, HITL Approval, etc.
    module = db.Column(db.String(50), nullable=False)  # Auth, Invoices, Leads, Resumes, Tickets, HITL, System
    description = db.Column(db.Text, nullable=False)
    status = db.Column(db.String(50), default='Success')  # Success, Warning, Info, Error
    ip_address = db.Column(db.String(50), default='127.0.0.1')
    
    created_at = db.Column(db.DateTime, default=utc_now)

    def to_dict(self):
        return {
            'id': self.id,
            'user_id': self.user_id,
            'user_name': self.user_name,
            'role': self.role,
            'department_name': self.department_name,
            'action': self.action,
            'module': self.module,
            'task_id': self.task_id,
            'description': self.description,
            'status': self.status,
            'created_at': self.created_at.strftime('%Y-%m-%d %H:%M:%S') if self.created_at else ''
        }


class Notification(db.Model):
    __tablename__ = 'notifications'
    
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    department_id = db.Column(db.Integer, nullable=True)
    role_target = db.Column(db.String(50), default='ALL')  # ALL, ADMIN, FINANCE, HR, SALES, SUPPORT, COMPLIANCE
    
    title = db.Column(db.String(150), nullable=False)
    message = db.Column(db.Text, nullable=False)
    module = db.Column(db.String(50), default='System')
    link = db.Column(db.String(255), nullable=True)
    
    is_read = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=utc_now)

    def to_dict(self):
        return {
            'id': self.id,
            'title': self.title,
            'message': self.message,
            'module': self.module,
            'link': self.link or '#',
            'is_read': self.is_read,
            'role_target': self.role_target,
            'created_at': self.created_at.strftime('%Y-%m-%d %H:%M') if self.created_at else ''
        }



class SystemSetting(db.Model):
    __tablename__ = 'system_settings'
    
    id = db.Column(db.Integer, primary_key=True)
    key = db.Column(db.String(100), unique=True, nullable=False)
    value = db.Column(db.String(255), nullable=False)
    description = db.Column(db.String(255), nullable=True)
    updated_at = db.Column(db.DateTime, default=utc_now, onupdate=utc_now)


# =============================================================================
# ENTERPRISE MULTI-AGENT PLATFORM MODELS (AI, RAG, ORCHESTRATION, SECURITY)
# =============================================================================

class AIAgent(db.Model):
    __tablename__ = 'ai_agents'

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    codename = db.Column(db.String(60), unique=True, nullable=False, index=True)
    role_title = db.Column(db.String(150), nullable=False)
    department_code = db.Column(db.String(50), default='COMPLIANCE', index=True)
    specialty = db.Column(db.String(80), nullable=False)  # support, finance, research, hr, documents, orchestrator
    avatar_icon = db.Column(db.String(50), default='bi-robot')
    accent_color = db.Column(db.String(30), default='primary')
    description = db.Column(db.Text, nullable=True)
    system_prompt = db.Column(db.Text, nullable=True)
    model_name = db.Column(db.String(80), default='gemini-2.5-flash')
    status = db.Column(db.String(30), default='Active')  # Active, Paused, Training, Offline
    autonomy_level = db.Column(db.String(40), default='Supervised')  # Autonomous, Supervised, Manual
    allowed_tools = db.Column(db.Text, default='[]')  # JSON allowlist for least-privilege security
    max_cost_per_task = db.Column(db.Float, default=0.50)
    daily_budget_usd = db.Column(db.Float, default=25.0)
    cost_spent_usd = db.Column(db.Float, default=0.0)
    tasks_completed = db.Column(db.Integer, default=0)
    tasks_escalated = db.Column(db.Integer, default=0)
    avg_confidence = db.Column(db.Float, default=90.0)
    avg_latency_ms = db.Column(db.Float, default=850.0)
    success_rate = db.Column(db.Float, default=96.0)
    is_builtin = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=utc_now)
    updated_at = db.Column(db.DateTime, default=utc_now, onupdate=utc_now)

    def get_allowed_tools(self):
        try:
            data = json.loads(self.allowed_tools or '[]')
            return data if isinstance(data, list) else []
        except Exception:
            return []

    def to_dict(self):
        return {
            'id': self.id,
            'name': self.name,
            'codename': self.codename,
            'role_title': self.role_title,
            'department_code': self.department_code,
            'specialty': self.specialty,
            'avatar_icon': self.avatar_icon,
            'accent_color': self.accent_color,
            'description': self.description or '',
            'system_prompt': self.system_prompt or '',
            'model_name': self.model_name,
            'status': self.status,
            'autonomy_level': self.autonomy_level,
            'allowed_tools': self.get_allowed_tools(),
            'max_cost_per_task': round(self.max_cost_per_task or 0.0, 2),
            'daily_budget_usd': round(self.daily_budget_usd or 0.0, 2),
            'cost_spent_usd': round(self.cost_spent_usd or 0.0, 4),
            'tasks_completed': self.tasks_completed or 0,
            'tasks_escalated': self.tasks_escalated or 0,
            'avg_confidence': round(self.avg_confidence or 0.0, 1),
            'avg_latency_ms': round(self.avg_latency_ms or 0.0, 0),
            'success_rate': round(self.success_rate or 0.0, 1),
            'is_builtin': self.is_builtin,
            'created_at': self.created_at.strftime('%Y-%m-%d %H:%M') if self.created_at else ''
        }


class AgentTask(db.Model):
    __tablename__ = 'agent_tasks'

    id = db.Column(db.Integer, primary_key=True)
    task_code = db.Column(db.String(40), unique=True, nullable=False, index=True)
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text, nullable=False)
    task_type = db.Column(db.String(60), default='general')  # support, finance, research, hr, document, multi_agent
    department_code = db.Column(db.String(50), default='COMPLIANCE', index=True)
    priority = db.Column(db.String(20), default='Medium')  # Low, Medium, High, Critical
    status = db.Column(db.String(40), default='Queued')  # Queued, Running, Awaiting Approval, Completed, Failed, Blocked
    assigned_agent_id = db.Column(db.Integer, db.ForeignKey('ai_agents.id'), nullable=True)
    assigned_agent = db.relationship('AIAgent', backref=db.backref('tasks', lazy=True))
    parent_task_id = db.Column(db.Integer, nullable=True)
    assigned_by_user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    assigned_by_name = db.Column(db.String(120), default='System Orchestrator')
    input_data = db.Column(db.Text, nullable=True)
    output_data = db.Column(db.Text, nullable=True)
    rag_sources = db.Column(db.Text, default='[]')  # JSON citations
    tools_used = db.Column(db.Text, default='[]')  # JSON list
    confidence = db.Column(db.Integer, default=0)
    risk_score = db.Column(db.Integer, default=0)
    requires_hitl = db.Column(db.Boolean, default=False)
    hitl_status = db.Column(db.String(40), default='None')  # None, Pending, Approved, Rejected
    execution_time_ms = db.Column(db.Integer, default=0)
    tokens_used = db.Column(db.Integer, default=0)
    cost_usd = db.Column(db.Float, default=0.0)
    created_at = db.Column(db.DateTime, default=utc_now)
    completed_at = db.Column(db.DateTime, nullable=True)

    def _safe_json_list(self, val):
        try:
            d = json.loads(val or '[]')
            return d if isinstance(d, list) else []
        except Exception:
            return []

    def to_dict(self):
        return {
            'id': self.id,
            'task_code': self.task_code,
            'title': self.title,
            'description': self.description,
            'task_type': self.task_type,
            'department_code': self.department_code,
            'priority': self.priority,
            'status': self.status,
            'assigned_agent_id': self.assigned_agent_id,
            'assigned_agent_name': self.assigned_agent.name if self.assigned_agent else 'Unassigned',
            'assigned_agent_codename': self.assigned_agent.codename if self.assigned_agent else '',
            'assigned_by_name': self.assigned_by_name,
            'output_data': self.output_data or '',
            'rag_sources': self._safe_json_list(self.rag_sources),
            'tools_used': self._safe_json_list(self.tools_used),
            'confidence': self.confidence,
            'risk_score': self.risk_score,
            'requires_hitl': self.requires_hitl,
            'hitl_status': self.hitl_status,
            'execution_time_ms': self.execution_time_ms,
            'tokens_used': self.tokens_used,
            'cost_usd': round(self.cost_usd or 0.0, 5),
            'created_at': self.created_at.strftime('%Y-%m-%d %H:%M:%S') if self.created_at else '',
            'completed_at': self.completed_at.strftime('%Y-%m-%d %H:%M:%S') if self.completed_at else None
        }


class AgentMessage(db.Model):
    __tablename__ = 'agent_messages'

    id = db.Column(db.Integer, primary_key=True)
    task_id = db.Column(db.Integer, db.ForeignKey('agent_tasks.id'), nullable=True, index=True)
    sender_type = db.Column(db.String(30), default='agent')  # agent, human, system, tool
    sender_name = db.Column(db.String(120), nullable=False)
    sender_agent_id = db.Column(db.Integer, db.ForeignKey('ai_agents.id'), nullable=True)
    receiver_agent_id = db.Column(db.Integer, db.ForeignKey('ai_agents.id'), nullable=True)
    receiver_name = db.Column(db.String(120), default='All')
    message_type = db.Column(db.String(40), default='delegation')  # delegation, reasoning, tool_call, critique, result, approval, alert
    content = db.Column(db.Text, nullable=False)
    metadata_json = db.Column(db.Text, default='{}')
    created_at = db.Column(db.DateTime, default=utc_now)

    def to_dict(self):
        try:
            meta = json.loads(self.metadata_json or '{}')
        except Exception:
            meta = {}
        return {
            'id': self.id,
            'task_id': self.task_id,
            'sender_type': self.sender_type,
            'sender_name': self.sender_name,
            'receiver_name': self.receiver_name,
            'message_type': self.message_type,
            'content': self.content,
            'metadata': meta,
            'created_at': self.created_at.strftime('%Y-%m-%d %H:%M:%S') if self.created_at else ''
        }


class AgentMemory(db.Model):
    __tablename__ = 'agent_memories'

    id = db.Column(db.Integer, primary_key=True)
    agent_id = db.Column(db.Integer, db.ForeignKey('ai_agents.id'), nullable=False, index=True)
    memory_type = db.Column(db.String(30), default='episodic')  # episodic, semantic, procedural, working
    key = db.Column(db.String(160), nullable=False)
    content = db.Column(db.Text, nullable=False)
    importance = db.Column(db.Integer, default=5)  # 1-10
    source_task_id = db.Column(db.Integer, nullable=True)
    created_at = db.Column(db.DateTime, default=utc_now)

    def to_dict(self):
        return {
            'id': self.id,
            'agent_id': self.agent_id,
            'memory_type': self.memory_type,
            'key': self.key,
            'content': self.content,
            'importance': self.importance,
            'source_task_id': self.source_task_id,
            'created_at': self.created_at.strftime('%Y-%m-%d %H:%M') if self.created_at else ''
        }


class AgentExecutionLog(db.Model):
    __tablename__ = 'agent_execution_logs'

    id = db.Column(db.Integer, primary_key=True)
    agent_id = db.Column(db.Integer, db.ForeignKey('ai_agents.id'), nullable=True, index=True)
    agent = db.relationship('AIAgent', backref=db.backref('execution_logs', lazy=True))
    task_id = db.Column(db.Integer, db.ForeignKey('agent_tasks.id'), nullable=True, index=True)
    department_code = db.Column(db.String(50), default='COMPLIANCE')
    model_used = db.Column(db.String(80), default='heuristic-engine')
    tool_called = db.Column(db.String(80), nullable=True)
    prompt_tokens = db.Column(db.Integer, default=0)
    completion_tokens = db.Column(db.Integer, default=0)
    total_tokens = db.Column(db.Integer, default=0)
    cost_usd = db.Column(db.Float, default=0.0)
    latency_ms = db.Column(db.Integer, default=0)
    confidence = db.Column(db.Integer, default=0)
    success = db.Column(db.Boolean, default=True)
    error_message = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, default=utc_now)

    def to_dict(self):
        return {
            'id': self.id,
            'agent_id': self.agent_id,
            'agent_name': self.agent.name if self.agent else 'System',
            'task_id': self.task_id,
            'department_code': self.department_code,
            'model_used': self.model_used,
            'tool_called': self.tool_called or '',
            'prompt_tokens': self.prompt_tokens,
            'completion_tokens': self.completion_tokens,
            'total_tokens': self.total_tokens,
            'cost_usd': round(self.cost_usd or 0.0, 5),
            'latency_ms': self.latency_ms,
            'confidence': self.confidence,
            'success': self.success,
            'created_at': self.created_at.strftime('%Y-%m-%d %H:%M:%S') if self.created_at else ''
        }


class KnowledgeDocument(db.Model):
    __tablename__ = 'knowledge_documents'

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    department_code = db.Column(db.String(50), default='ALL', index=True)
    category = db.Column(db.String(80), default='Policy')  # Policy, SOP, Finance, HR, Support, Research, Security
    file_name = db.Column(db.String(255), nullable=True)
    source_type = db.Column(db.String(40), default='text')  # text, pdf, docx, upload
    content = db.Column(db.Text, nullable=False)
    chunk_count = db.Column(db.Integer, default=0)
    status = db.Column(db.String(30), default='Indexed')
    uploaded_by = db.Column(db.String(120), default='Admin')
    created_at = db.Column(db.DateTime, default=utc_now)

    chunks = db.relationship('KnowledgeChunk', backref='document', lazy=True, cascade='all, delete-orphan')

    def to_dict(self):
        return {
            'id': self.id,
            'title': self.title,
            'department_code': self.department_code,
            'category': self.category,
            'file_name': self.file_name or '',
            'source_type': self.source_type,
            'chunk_count': self.chunk_count,
            'status': self.status,
            'uploaded_by': self.uploaded_by,
            'preview': (self.content or '')[:220],
            'created_at': self.created_at.strftime('%Y-%m-%d %H:%M') if self.created_at else ''
        }


class KnowledgeChunk(db.Model):
    __tablename__ = 'knowledge_chunks'

    id = db.Column(db.Integer, primary_key=True)
    document_id = db.Column(db.Integer, db.ForeignKey('knowledge_documents.id'), nullable=False, index=True)
    chunk_index = db.Column(db.Integer, default=0)
    content = db.Column(db.Text, nullable=False)
    keywords = db.Column(db.Text, default='')
    token_count = db.Column(db.Integer, default=0)
    created_at = db.Column(db.DateTime, default=utc_now)


class WorkflowRule(db.Model):
    __tablename__ = 'workflow_rules'

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(160), nullable=False)
    description = db.Column(db.Text, nullable=True)
    trigger_event = db.Column(db.String(80), nullable=False)  # invoice_uploaded, ticket_created, lead_scored, resume_uploaded, document_uploaded
    condition_json = db.Column(db.Text, default='{}')
    target_agent_id = db.Column(db.Integer, db.ForeignKey('ai_agents.id'), nullable=True)
    target_agent = db.relationship('AIAgent', backref=db.backref('workflow_rules', lazy=True))
    action_type = db.Column(db.String(80), default='delegate_agent')  # delegate_agent, escalate_hitl, trigger_webhook, multi_agent_chain
    action_config_json = db.Column(db.Text, default='{}')
    is_active = db.Column(db.Boolean, default=True)
    run_count = db.Column(db.Integer, default=0)
    last_run_at = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, default=utc_now)

    def to_dict(self):
        return {
            'id': self.id,
            'name': self.name,
            'description': self.description or '',
            'trigger_event': self.trigger_event,
            'condition_json': self.condition_json or '{}',
            'target_agent_id': self.target_agent_id,
            'target_agent_name': self.target_agent.name if self.target_agent else 'Sentinel Orchestrator',
            'action_type': self.action_type,
            'is_active': self.is_active,
            'run_count': self.run_count or 0,
            'last_run_at': self.last_run_at.strftime('%Y-%m-%d %H:%M') if self.last_run_at else 'Never',
            'created_at': self.created_at.strftime('%Y-%m-%d %H:%M') if self.created_at else ''
        }


class IntegrationConnector(db.Model):
    __tablename__ = 'integration_connectors'

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    provider = db.Column(db.String(60), nullable=False)  # slack, salesforce, sap, email_smtp, google_drive, jira, webhook
    category = db.Column(db.String(60), default='Communication')
    endpoint_url = db.Column(db.String(500), nullable=True)
    status = db.Column(db.String(30), default='Connected')  # Connected, Disconnected, Error, Simulated
    config_json = db.Column(db.Text, default='{}')
    events_sent = db.Column(db.Integer, default=0)
    last_sync_at = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, default=utc_now)

    def to_dict(self):
        return {
            'id': self.id,
            'name': self.name,
            'provider': self.provider,
            'category': self.category,
            'endpoint_url': self.endpoint_url or '',
            'status': self.status,
            'events_sent': self.events_sent or 0,
            'last_sync_at': self.last_sync_at.strftime('%Y-%m-%d %H:%M') if self.last_sync_at else 'Never',
            'created_at': self.created_at.strftime('%Y-%m-%d %H:%M') if self.created_at else ''
        }


class SecurityEvent(db.Model):
    __tablename__ = 'security_events'

    id = db.Column(db.Integer, primary_key=True)
    event_type = db.Column(db.String(80), nullable=False, index=True)  # prompt_injection, rbac_denied, tool_blocked, pii_redacted, auth_alert, pentest
    severity = db.Column(db.String(20), default='Medium')  # Low, Medium, High, Critical
    source_user = db.Column(db.String(120), default='Unknown')
    source_ip = db.Column(db.String(50), default='127.0.0.1')
    agent_id = db.Column(db.Integer, db.ForeignKey('ai_agents.id'), nullable=True)
    risk_score = db.Column(db.Integer, default=0)
    blocked = db.Column(db.Boolean, default=True)
    payload_snippet = db.Column(db.Text, nullable=True)
    details = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, default=utc_now)

    def to_dict(self):
        return {
            'id': self.id,
            'event_type': self.event_type,
            'severity': self.severity,
            'source_user': self.source_user,
            'source_ip': self.source_ip,
            'risk_score': self.risk_score,
            'blocked': self.blocked,
            'payload_snippet': (self.payload_snippet or '')[:180],
            'details': self.details or '',
            'created_at': self.created_at.strftime('%Y-%m-%d %H:%M:%S') if self.created_at else ''
        }


class PenTestRun(db.Model):
    __tablename__ = 'pentest_runs'

    id = db.Column(db.Integer, primary_key=True)
    suite_name = db.Column(db.String(150), default='Enterprise AI Security Suite v1.0')
    total_tests = db.Column(db.Integer, default=0)
    passed = db.Column(db.Integer, default=0)
    failed = db.Column(db.Integer, default=0)
    risk_rating = db.Column(db.String(30), default='Low')
    results_json = db.Column(db.Text, default='[]')
    run_by = db.Column(db.String(120), default='Admin')
    created_at = db.Column(db.DateTime, default=utc_now)

    def to_dict(self):
        try:
            results = json.loads(self.results_json or '[]')
        except Exception:
            results = []
        return {
            'id': self.id,
            'suite_name': self.suite_name,
            'total_tests': self.total_tests,
            'passed': self.passed,
            'failed': self.failed,
            'risk_rating': self.risk_rating,
            'results': results,
            'run_by': self.run_by,
            'created_at': self.created_at.strftime('%Y-%m-%d %H:%M:%S') if self.created_at else ''
        }
