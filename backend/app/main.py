import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.database import engine, Base, SessionLocal
from app.routers import auth, employees, activities, analytics, risk, investigations, alerts
from app.models.models import Role, Department, Employee, Device, ActivityLog, Investigation, Alert, RiskScore
from app.analytics.risk_engine import recalculate_all_employee_risk_scores
from app.analytics.alert_engine import generate_security_alerts_from_risk

# Initialize database schema tables automatically
Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="Insider Threat Behavioral Intelligence System API",
    description="Production-level API for identity monitoring, RBAC, employee profiles, activity logs, risk scoring, and threat investigations.",
    version="2.0.0"
)

# Use exact origins without paths or trailing slashes.
default_origins = [
    "https://insider-threat-behavioral-intellige.vercel.app",
    "https://insider-threat-behavioral-intellige-orcin.vercel.app",
]
frontend_url = os.getenv("FRONTEND_URL", "").strip().rstrip("/")
if frontend_url and frontend_url not in default_origins:
    default_origins.append(frontend_url)

extra_origins = os.getenv("CORS_ORIGINS", "")
for origin in extra_origins.split(","):
    cleaned = origin.strip().rstrip("/")
    if cleaned and cleaned not in default_origins:
        default_origins.append(cleaned)

if not os.getenv("RENDER"):
    for local_origin in ("http://localhost:3000", "http://localhost:5173"):
        if local_origin not in default_origins:
            default_origins.append(local_origin)

app.add_middleware(
    CORSMiddleware,
    allow_origins=default_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "HEAD"],
    allow_headers=["Authorization", "Content-Type", "Accept"],
)

# Security Headers Middleware (Clickjacking, MIME Sniffing, XSS protection)
@app.middleware("http")
async def add_security_headers(request, call_next):
    response = await call_next(request)
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-XSS-Protection"] = "1; mode=block"
    response.headers["Content-Security-Policy"] = "default-src 'self' 'unsafe-inline' 'unsafe-eval' https://cdn.jsdelivr.net"
    return response

# Register routes
app.include_router(auth.router, prefix="/api")
app.include_router(employees.router, prefix="/api")
app.include_router(activities.router, prefix="/api")
app.include_router(analytics.router, prefix="/api")
app.include_router(risk.router, prefix="/api")
app.include_router(investigations.router, prefix="/api")
app.include_router(alerts.router, prefix="/api")


@app.on_event("startup")
def seed_system_data():
    db = SessionLocal()
    try:
        # 1. Seed Roles
        roles = [
            {"name": "Administrator", "description": "Full system control, employee management, and configuration capability."},
            {"name": "Security Manager", "description": "Organizational risk oversight, reporting, and policy monitoring."},
            {"name": "SOC Engineer", "description": "Monitors network logs, ingests telemetry, and manages investigations."},
            {"name": "Security Analyst", "description": "Performs investigative research, filters anomalies, and analyzes log profiles."}
        ]
        db_roles = {}
        for r in roles:
            existing = db.query(Role).filter(Role.name == r["name"]).first()
            if not existing:
                db_role = Role(name=r["name"], description=r["description"])
                db.add(db_role)
                db.flush()
                db_roles[r["name"]] = db_role
            else:
                db_roles[r["name"]] = existing

        # 2. Seed Departments
        departments = [
            {"name": "Information Technology", "description": "Manages hardware, software, network configurations, and database endpoints."},
            {"name": "Engineering", "description": "Develops product lines, codebase repositories, and service backends."},
            {"name": "Finance", "description": "Processes corporate transactions, invoices, and bank integrations."},
            {"name": "Human Resources", "description": "Oversees employee relations, onboarding, and internal corporate compliance."}
        ]
        db_depts = {}
        for d in departments:
            existing = db.query(Department).filter(Department.name == d["name"]).first()
            if not existing:
                db_dept = Department(name=d["name"], description=d["description"])
                db.add(db_dept)
                db.flush()
                db_depts[d["name"]] = db_dept
            else:
                db_depts[d["name"]] = existing

        db.commit()

        # 2.5 Seed Default Administrator (for testing auth flows out-of-the-box)
        from app.models.models import User
        from app.core.security import get_password_hash
        admin_role = db_roles["Administrator"]
        existing_admin = db.query(User).filter(User.email == "admin@company.com").first()
        if not existing_admin:
            db_admin = User(
                full_name="Administrator Operator",
                username="admin_corp",
                email="admin@company.com",
                hashed_password=get_password_hash("AdminPass123!"),
                role_id=admin_role.id,
                email_verified=True,
                auth_provider="local"
            )
            db.add(db_admin)
            db.commit()

        # 3. Seed Employee Profiles (if empty)
        if db.query(Employee).count() == 0:
            emp1 = Employee(
                employee_id="EMP-10023",
                name="John Doe",
                email="john.doe@company.com",
                department_id=db_depts["Engineering"].id,
                designation="Senior Software Engineer",
                manager_id=None,
                access_privileges="CODE_WRITE, DATABASE_READ, VPN_ACCESS"
            )
            db.add(emp1)
            db.flush()

            emp2 = Employee(
                employee_id="EMP-10087",
                name="Jane Smith",
                email="jane.smith@company.com",
                department_id=db_depts["Finance"].id,
                designation="Financial Analyst",
                manager_id=None,
                access_privileges="FINANCE_WRITE, BANKING_ACCESS"
            )
            db.add(emp2)
            db.flush()

            # Link employee reporting manager
            emp1.manager_id = emp2.id
            db.add(emp1)

            # 4. Seed Devices
            dev1 = Device(
                device_id="DEV-LAP-889",
                device_name="John's MacBook Pro",
                device_type="Laptop",
                ip_address="192.168.1.15",
                mac_address="00:1A:2B:3C:4D:5E",
                employee_id=emp1.id,
                status="Active"
            )
            dev2 = Device(
                device_id="DEV-DESK-201",
                device_name="Jane's Office PC",
                device_type="Desktop",
                ip_address="192.168.2.110",
                mac_address="AA:BB:CC:DD:EE:FF",
                employee_id=emp2.id,
                status="Active"
            )
            db.add(dev1)
            db.add(dev2)
            db.flush()

            # 5. Seed Activity Logs (Login, File, USB, Email, Network)
            logs = [
                {
                    "employee_id": emp1.id,
                    "device_id": dev1.id,
                    "event_type": "Login",
                    "severity": "Low",
                    "details": {"auth_method": "Password", "ip": "192.168.1.15", "status": "Success"}
                },
                {
                    "employee_id": emp1.id,
                    "device_id": dev1.id,
                    "event_type": "File Access",
                    "severity": "Low",
                    "details": {"file_path": "/src/app/main.py", "action": "Read"}
                },
                {
                    "employee_id": emp1.id,
                    "device_id": dev1.id,
                    "event_type": "File Upload",
                    "severity": "Medium",
                    "details": {"file_name": "source_code_leak.zip", "size_mb": 45, "destination": "external-s3-bucket"}
                },
                {
                    "employee_id": emp1.id,
                    "device_id": dev1.id,
                    "event_type": "USB Usage",
                    "severity": "High",
                    "details": {"device_vendor": "SanDisk", "action": "Mount", "serial": "USB-990-221"}
                },
                {
                    "employee_id": emp2.id,
                    "device_id": dev2.id,
                    "event_type": "Login",
                    "severity": "Low",
                    "details": {"auth_method": "MFA", "ip": "192.168.2.110", "status": "Success"}
                },
                {
                    "employee_id": emp2.id,
                    "device_id": dev2.id,
                    "event_type": "File Download",
                    "severity": "Critical",
                    "details": {"file_name": "Q3_payroll_report.xlsx", "size_mb": 12, "classification": "Highly Confidential"}
                },
                {
                    "employee_id": emp2.id,
                    "device_id": dev2.id,
                    "event_type": "Email Activity",
                    "severity": "High",
                    "details": {"recipient": "competitor@external.com", "attachments": ["payroll_records.csv"], "subject": "Salary statistics"}
                },
                {
                    "employee_id": emp1.id,
                    "device_id": dev1.id,
                    "event_type": "Network Activity",
                    "severity": "Medium",
                    "details": {"destination_ip": "185.220.101.5", "port": 443, "bytes_sent": 849201, "domain": "tor-exit-node.net"}
                }
            ]
            for log in logs:
                db_log = ActivityLog(
                    employee_id=log["employee_id"],
                    device_id=log["device_id"],
                    event_type=log["event_type"],
                    severity=log["severity"],
                    details=log["details"]
                )
                db.add(db_log)

            db.commit()

            # Seed 100 mock users dataset
            from app.seed_users_postgres import seed_100_users
            seed_100_users(db)

        # 5. Recalculate Risk Scores & Seed Initial Investigation Cases if clean
        recalculate_all_employee_risk_scores(db)
        generate_security_alerts_from_risk(db)

        if db.query(Investigation).count() == 0:
            high_risk_scores = db.query(RiskScore).filter(RiskScore.risk_score >= 50.0).all()
            for r in high_risk_scores[:5]:
                emp = r.employee
                if not emp:
                    continue
                inv = Investigation(
                    title=f"High-Risk Behavioral Anomaly - {emp.name}",
                    employee_id=emp.id,
                    severity="Critical" if r.risk_score >= 75.0 else "High",
                    status="Open" if r.risk_score >= 70.0 else "In Progress",
                    summary=f"Automated threat case initialized for {emp.name} ({emp.employee_id}) due to Insider Risk Score {r.risk_score}/100. {r.explanation}",
                    assigned_analyst_name="SOC Lead Analyst",
                    evidence_payload={
                        "risk_score": r.risk_score,
                        "risk_level": r.risk_level,
                        "threat_prediction": r.threat_prediction,
                        "explanation": r.explanation
                    }
                )
                db.add(inv)
            db.commit()

    except Exception as e:
        db.rollback()
        print(f"Error seeding database: {e}")
    finally:
        db.close()


@app.get("/")
def read_root():
    return {"status": "healthy", "service": "Insider Threat Behavioral Intelligence System API"}


@app.get("/health")
def health_check():
    return {"status": "ok"}
