import os
from pathlib import Path
from dotenv import load_dotenv

# Load .env file
load_dotenv()

BASE_DIR = Path(__file__).resolve().parent

class Config:
    SECRET_KEY = os.getenv("SECRET_KEY", "smartbiz-hackathon-super-secret-key-2026")
    
    # Database
    DATABASE_DIR = BASE_DIR / "database"
    DATABASE_DIR.mkdir(exist_ok=True)
    SQLALCHEMY_DATABASE_URI = os.getenv(
        "DATABASE_URL", 
        f"sqlite:///{DATABASE_DIR / 'smartbiz.db'}"
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    
    # Uploads
    UPLOAD_FOLDER = BASE_DIR / "uploads"
    UPLOAD_FOLDER.mkdir(exist_ok=True)
    SAMPLES_FOLDER = UPLOAD_FOLDER / "samples"
    SAMPLES_FOLDER.mkdir(exist_ok=True)
    MAX_CONTENT_LENGTH = 16 * 1024 * 1024  # 16 MB max file upload
    ALLOWED_EXTENSIONS = {"pdf", "docx", "txt", "png", "jpg", "jpeg"}
    
    # AI Service Configuration
    # Ollama powers the interactive Local AI Assistant drawer
    OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
    OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "qwen3:8b")
    # Google Gemini powers all Enterprise Automation Tasks & AI Copilot
    GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
    GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.7-flash")
    
    # Business Automation Confidence Thresholds (0 - 100)
    AUTO_PROCESS_THRESHOLD = int(os.getenv("AUTO_PROCESS_THRESHOLD", "80"))
    HITL_REVIEW_THRESHOLD = int(os.getenv("HITL_REVIEW_THRESHOLD", "60"))
    
    # Departments & Roles
    DEPARTMENTS = [
        {"name": "Finance & Accounting", "code": "FINANCE"},
        {"name": "Human Resources (HR)", "code": "HR"},
        {"name": "Sales & Business Development", "code": "SALES"},
        {"name": "Customer Support & Service", "code": "SUPPORT"},
        {"name": "Operations & Compliance", "code": "COMPLIANCE"}
    ]
    DEPARTMENT_CODES = ["FINANCE", "HR", "SALES", "SUPPORT", "COMPLIANCE"]
    ROLES = ["ADMIN", "FINANCE", "HR", "SALES", "SUPPORT", "COMPLIANCE"]

