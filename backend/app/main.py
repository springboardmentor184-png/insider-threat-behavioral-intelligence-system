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
allowed_origins = ["https://insider-threat-behavioral-intellige.vercel.app"]
if not os.getenv("RENDER"):
    allowed_origins.extend(["http://localhost:3000", "http://localhost:5173"])

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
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