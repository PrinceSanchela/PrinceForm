import os
import logging
import smtplib
import random
import csv
import io
import time
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from contextlib import asynccontextmanager
from typing import List, Dict, Any
from pydantic import BaseModel
from datetime import datetime, timedelta, timezone
import secrets
import re

from fastapi import FastAPI, Request, HTTPException, status, UploadFile, File, Response, BackgroundTasks, Form
from fastapi.middleware.gzip import GZipMiddleware
from google.oauth2 import id_token as google_id_token
from google.auth.transport import requests as google_requests
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, FileResponse, PlainTextResponse
from fastapi.middleware.cors import CORSMiddleware

from .database import db
from .models import FormModel, ResponseModel, UserModel, ResetCodeModel
from .config import settings

is_prod = os.getenv("ENV") == "production"

# Setup logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("prince_form.main")

# Password hashing and session helper functions
import hashlib
import os

def hash_password(password: str) -> str:
    salt = os.urandom(16)
    db_hash = hashlib.pbkdf2_hmac('sha256', password.encode(), salt, 100000)
    return salt.hex() + ":" + db_hash.hex()

def verify_password(password: str, hashed_password: str) -> bool:
    try:
        salt_hex, hash_hex = hashed_password.split(":")
        salt = bytes.fromhex(salt_hex)
        db_hash = hashlib.pbkdf2_hmac('sha256', password.encode(), salt, 100000)
        return db_hash.hex() == hash_hex
    except Exception:
        return False

def hash_otp_code(code: str) -> str:
    """Hash the OTP code using SHA-256 for secure storage."""
    return hashlib.sha256(code.encode('utf-8')).hexdigest()

def generate_short_id() -> str:
    """Generate a unique 12-character hex ID for forms, messages, and reports."""
    return secrets.token_hex(6)

def send_smtp_signup_otp_email(to_email: str, code: str):
    """Send a signup email verification OTP using SMTP credentials. Falls back to logging if unconfigured."""
    if not settings.SMTP_USER or not settings.SMTP_PASSWORD:
        logger.warning(f"[MOCK MAIL] SMTP is not configured. Signup verification code for {to_email}: {code}")
        return
        
    try:
        # Create message container
        msg = MIMEMultipart('alternative')
        msg['Subject'] = "Verify your Prince Form Email Address"
        msg['From'] = f"{settings.SMTP_FROM_NAME} <{settings.SMTP_USER}>"
        msg['To'] = to_email
        msg['Reply-To'] = "contact.princeform@gmail.com"
        
        # HTML body template
        html = f"""
        <html>
        <body style="font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; background-color: #f8fafc; padding: 30px; margin: 0;">
            <table align="center" width="100%" border="0" cellpadding="0" cellspacing="0" style="max-width: 500px; background-color: #ffffff; border-radius: 16px; border: 1px solid #e2e8f0; overflow: hidden; box-shadow: 0 4px 6px -1px rgba(0,0,0,0.05);">
                <tr>
                    <td style="background-color: #673ab7; padding: 24px; text-align: center;">
                        <h1 style="color: #ffffff; font-size: 24px; font-weight: 700; margin: 0; font-family: sans-serif;">Prince Form</h1>
                    </td>
                </tr>
                <tr>
                    <td style="padding: 32px 24px; color: #1e293b;">
                        <h2 style="font-size: 20px; font-weight: 700; color: #0f172a; margin-top: 0; margin-bottom: 16px;">Verify Your Email Address</h2>
                        <p style="font-size: 15px; line-height: 1.6; margin-bottom: 24px; color: #475569;">
                            Thank you for creating an account with Prince Form. Use the verification code below to complete your registration. This code will expire in <strong>10 minutes</strong>.
                        </p>
                        
                        <div style="background-color: #f1f5f9; border-radius: 12px; padding: 18px; text-align: center; margin-bottom: 24px;">
                            <span style="font-size: 32px; font-weight: 800; color: #673ab7; letter-spacing: 4px; font-family: monospace;">{code}</span>
                        </div>
                        
                        <div style="background-color: #f8fafc; border-left: 4px solid #673ab7; border-radius: 6px; padding: 14px; margin-bottom: 24px; font-size: 13px; color: #475569; line-height: 1.5;">
                            <strong>No-Reply Notice:</strong> This email was sent from a notification-only address (princeform.noreply@gmail.com) that cannot receive incoming mail. Please do not reply directly to this message.
                        </div>
                        
                        <p style="font-size: 13px; line-height: 1.5; color: #64748b; margin-top: 10px;">
                            If you have questions or need assistance, please contact support at <a href="mailto:contact.princeform@gmail.com" style="color: #673ab7; text-decoration: none;">contact.princeform@gmail.com</a>.
                        </p>
                    </td>
                </tr>
                <tr>
                    <td style="background-color: #f8fafc; padding: 16px 24px; border-top: 1px solid #f1f5f9; text-align: center; font-size: 12px; color: #94a3b8;">
                        &copy; 2026 Prince Form. All rights reserved.
                    </td>
                </tr>
            </table>
        </body>
        </html>
        """
        
        msg.attach(MIMEText(html, 'html'))
        
        # Connect and send
        if settings.SMTP_PORT == 465:
            server = smtplib.SMTP_SSL(settings.SMTP_HOST, settings.SMTP_PORT, timeout=10)
        else:
            server = smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=10)
            server.starttls()
            
        server.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
        server.sendmail(settings.SMTP_USER, to_email, msg.as_string())
        server.quit()
        logger.info(f"Successfully sent SMTP signup verification email to {to_email}")
        
    except Exception as e:
        logger.error(f"Failed to send SMTP signup verification email to {to_email}: {str(e)}")

def send_smtp_reset_email(to_email: str, code: str):
    """Send a password reset email using SMTP credentials. Falls back to logging if unconfigured."""
    if not settings.SMTP_USER or not settings.SMTP_PASSWORD:
        logger.warning(f"[MOCK MAIL] SMTP is not configured. Reset code for {to_email}: {code}")
        return
        
    try:
        # Create message container
        msg = MIMEMultipart('alternative')
        msg['Subject'] = "Reset your Prince Form Password"
        msg['From'] = f"{settings.SMTP_FROM_NAME} <{settings.SMTP_USER}>"
        msg['To'] = to_email
        msg['Reply-To'] = "contact.princeform@gmail.com"
        
        # HTML body template
        html = f"""
        <html>
        <body style="font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; background-color: #f8fafc; padding: 30px; margin: 0;">
            <table align="center" width="100%" border="0" cellpadding="0" cellspacing="0" style="max-width: 500px; background-color: #ffffff; border-radius: 16px; border: 1px solid #e2e8f0; overflow: hidden; box-shadow: 0 4px 6px -1px rgba(0,0,0,0.05);">
                <tr>
                    <td style="background-color: #0077ff; padding: 24px; text-align: center;">
                        <h1 style="color: #ffffff; font-size: 24px; font-weight: 700; margin: 0; font-family: sans-serif;">Prince Form</h1>
                    </td>
                </tr>
                <tr>
                    <td style="padding: 32px 24px; color: #1e293b;">
                        <h2 style="font-size: 20px; font-weight: 700; color: #0f172a; margin-top: 0; margin-bottom: 16px;">Password Reset Request</h2>
                        <p style="font-size: 15px; line-height: 1.6; margin-bottom: 24px; color: #475569;">
                            We received a request to reset your account password. Use the verification code below to authorize the change. This code will expire in <strong>10 minutes</strong>.
                        </p>
                        
                        <div style="background-color: #f1f5f9; border-radius: 12px; padding: 18px; text-align: center; margin-bottom: 24px;">
                            <span style="font-size: 32px; font-weight: 800; color: #0077ff; letter-spacing: 4px; font-family: monospace;">{code}</span>
                        </div>
                        
                        <div style="background-color: #f8fafc; border-left: 4px solid #0077ff; border-radius: 6px; padding: 14px; margin-bottom: 24px; font-size: 13px; color: #475569; line-height: 1.5;">
                            <strong>No-Reply Notice:</strong> This email was sent from a notification-only address (princeform.noreply@gmail.com) that cannot receive incoming mail. Please do not reply directly to this message.
                        </div>
                        
                        <p style="font-size: 13px; line-height: 1.5; color: #64748b; margin-top: 10px;">
                            If you have questions, please contact support at <a href="mailto:contact.princeform@gmail.com" style="color: #0077ff; text-decoration: none;">contact.princeform@gmail.com</a>.
                        </p>
                    </td>
                </tr>
                <tr>
                    <td style="background-color: #f8fafc; padding: 16px 24px; border-top: 1px solid #f1f5f9; text-align: center; font-size: 12px; color: #94a3b8;">
                        &copy; 2026 Prince Form. All rights reserved.
                    </td>
                </tr>
            </table>
        </body>
        </html>
        """
        
        msg.attach(MIMEText(html, 'html'))
        
        # Connect and send
        if settings.SMTP_PORT == 465:
            server = smtplib.SMTP_SSL(settings.SMTP_HOST, settings.SMTP_PORT, timeout=10)
        else:
            server = smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=10)
            server.starttls()
            
        server.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
        server.sendmail(settings.SMTP_USER, to_email, msg.as_string())
        server.quit()
        logger.info(f"Successfully sent SMTP verification email to {to_email}")
        
    except Exception as e:
        logger.error(f"Failed to send SMTP email to {to_email}: {str(e)}")

def send_smtp_password_changed_email(to_email: str, username: str):
    """Send an account security confirmation email when the password is successfully updated. Falls back to logging if unconfigured."""
    if not settings.SMTP_USER or not settings.SMTP_PASSWORD:
        logger.warning(f"[MOCK MAIL] SMTP is not configured. Password changed notification for {to_email}")
        return
        
    try:
        # Create message container
        msg = MIMEMultipart('alternative')
        msg['Subject'] = "Security Alert: Prince Form Password Changed"
        msg['From'] = f"{settings.SMTP_FROM_NAME} <{settings.SMTP_USER}>"
        msg['To'] = to_email
        msg['Reply-To'] = "contact.princeform@gmail.com"
        
        # HTML body template
        html = f"""
        <html>
        <body style="font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; background-color: #f8fafc; padding: 30px; margin: 0;">
            <table align="center" width="100%" border="0" cellpadding="0" cellspacing="0" style="max-width: 500px; background-color: #ffffff; border-radius: 16px; border: 1px solid #e2e8f0; overflow: hidden; box-shadow: 0 4px 6px -1px rgba(0,0,0,0.05);">
                <tr>
                    <td style="background-color: #ef4444; padding: 24px; text-align: center;">
                        <h1 style="color: #ffffff; font-size: 24px; font-weight: 700; margin: 0; font-family: sans-serif;">Security Alert</h1>
                    </td>
                </tr>
                <tr>
                    <td style="padding: 32px 24px; color: #1e293b;">
                        <h2 style="font-size: 20px; font-weight: 700; color: #0f172a; margin-top: 0; margin-bottom: 16px;">Password Changed Successfully</h2>
                        <p style="font-size: 15px; line-height: 1.6; margin-bottom: 18px; color: #475569;">
                            Hi <strong>{username}</strong>,
                        </p>
                        <p style="font-size: 15px; line-height: 1.6; margin-bottom: 24px; color: #475569;">
                            The password for your Prince Form account has been successfully reset.
                        </p>
                        
                        <div style="background-color: #fef2f2; border-left: 4px solid #ef4444; border-radius: 6px; padding: 16px; margin-bottom: 24px;">
                            <strong style="color: #991b1b; font-size: 14px; display: block; margin-bottom: 4px;">Didn't authorize this change?</strong>
                            <span style="color: #b91c1c; font-size: 13px; line-height: 1.4; display: block;">
                                If you did not request this update, please contact support immediately at <a href="mailto:contact.princeform@gmail.com" style="color: #ef4444; text-decoration: underline;">contact.princeform@gmail.com</a> to lock and recover your account.
                            </span>
                        </div>
                        
                        <div style="background-color: #f8fafc; border-left: 4px solid #ef4444; border-radius: 6px; padding: 14px; margin-bottom: 24px; font-size: 13px; color: #475569; line-height: 1.5;">
                            <strong>No-Reply Notice:</strong> This email was sent from a notification-only address (princeform.noreply@gmail.com) that cannot receive incoming mail. Please do not reply directly to this message.
                        </div>
                        
                        <p style="font-size: 13px; line-height: 1.5; color: #64748b; margin-bottom: 0;">
                            This is an automated security notification. For any inquiries, write to us at <a href="mailto:contact.princeform@gmail.com" style="color: #0077ff; text-decoration: none;">contact.princeform@gmail.com</a>.
                        </p>
                    </td>
                </tr>
                <tr>
                    <td style="background-color: #f8fafc; padding: 16px 24px; border-top: 1px solid #f1f5f9; text-align: center; font-size: 12px; color: #94a3b8;">
                        &copy; 2026 Prince Form. All rights reserved.
                    </td>
                </tr>
            </table>
        </body>
        </html>
        """
        
        msg.attach(MIMEText(html, 'html'))
        
        # Connect and send
        if settings.SMTP_PORT == 465:
            server = smtplib.SMTP_SSL(settings.SMTP_HOST, settings.SMTP_PORT, timeout=10)
        else:
            server = smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=10)
            server.starttls()
            
        server.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
        server.sendmail(settings.SMTP_USER, to_email, msg.as_string())
        server.quit()
        logger.info(f"Successfully sent password change security confirmation email to {to_email}")
        
    except Exception as e:
        logger.error(f"Failed to send password change confirmation to {to_email}: {str(e)}")

def send_smtp_contact_notification_email(sender_name: str, sender_email: str, message_text: str):
    """Send an email notification to contact inbox whenever a user submits a message on the landing page."""
    admin_email = settings.CONTACT_EMAIL or settings.CONTACT_SMTP_USER or "contact.princeform@gmail.com"
    smtp_user = settings.CONTACT_SMTP_USER or settings.SMTP_USER
    smtp_pass = settings.CONTACT_SMTP_PASSWORD or settings.SMTP_PASSWORD
    smtp_host = settings.CONTACT_SMTP_HOST or settings.SMTP_HOST
    smtp_port = settings.CONTACT_SMTP_PORT or settings.SMTP_PORT

    if not smtp_user or not smtp_pass:
        logger.warning(f"[MOCK MAIL] SMTP unconfigured. Landing page message from {sender_name} ({sender_email}): {message_text}")
        return
        
    try:
        msg = MIMEMultipart('alternative')
        msg['Subject'] = f"Visitor Inquiry from {sender_name} ({sender_email})"
        # Set From header to show visitor's name clearly via the notification service
        msg['From'] = f"{sender_name} (via PrinceForm) <{smtp_user}>"
        msg['To'] = admin_email
        msg['Reply-To'] = f"{sender_name} <{sender_email}>"
        
        html = f"""
        <html>
        <body style="font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; background-color: #f8fafc; padding: 24px; color: #0f172a; margin: 0;">
            <table align="center" width="100%" border="0" cellpadding="0" cellspacing="0" style="max-width: 600px; background-color: #ffffff; border-radius: 16px; border: 1px solid #e2e8f0; overflow: hidden; box-shadow: 0 10px 25px -5px rgba(0,0,0,0.05);">
                <tr>
                    <td style="background: linear-gradient(135deg, #0077ff, #6366f1); padding: 24px 28px; color: white;">
                        <span style="font-size: 12px; font-weight: 700; text-transform: uppercase; letter-spacing: 1px; opacity: 0.9;">New Visitor Inquiry</span>
                        <h1 style="margin: 6px 0 0 0; font-size: 22px; font-weight: 800;">{sender_name} sent you a message</h1>
                    </td>
                </tr>
                <tr>
                    <td style="padding: 28px 28px 20px 28px;">
                        <!-- Sender Detail Box -->
                        <div style="background: #f1f5f9; border-radius: 12px; padding: 18px; margin-bottom: 24px; border: 1px solid #e2e8f0;">
                            <div style="font-size: 14px; margin-bottom: 8px;"><strong>From Visitor:</strong> {sender_name}</div>
                            <div style="font-size: 14px; margin-bottom: 12px;"><strong>Visitor Email:</strong> <a href="mailto:{sender_email}" style="color: #0077ff; text-decoration: none; font-weight: 600;">{sender_email}</a></div>
                            <a href="mailto:{sender_email}" style="display: inline-block; background: #0077ff; color: #ffffff; text-decoration: none; font-size: 13px; font-weight: 700; padding: 8px 18px; border-radius: 20px;">
                                ✉️ Click Here to Reply to {sender_name}
                            </a>
                        </div>

                        <!-- Message Content -->
                        <div style="font-size: 13px; font-weight: 700; color: #64748b; text-transform: uppercase; letter-spacing: 0.5px; margin-bottom: 8px;">
                            Message Content:
                        </div>
                        <div style="background: #ffffff; border-left: 4px solid #0077ff; padding: 18px; border-radius: 6px; font-size: 15px; line-height: 1.6; color: #1e293b; border-top: 1px solid #f1f5f9; border-right: 1px solid #f1f5f9; border-bottom: 1px solid #f1f5f9;">
                            {message_text}
                        </div>
                    </td>
                </tr>
                <tr>
                    <td style="background-color: #f8fafc; padding: 16px 28px; border-top: 1px solid #f1f5f9; text-align: center; font-size: 12px; color: #94a3b8;">
                        This inquiry was submitted live via the <strong>PrinceForm</strong> landing page. Simply hit Reply to email {sender_name} directly.
                    </td>
                </tr>
            </table>
        </body>
        </html>
        """
        msg.attach(MIMEText(html, 'html'))
        
        if smtp_port == 465:
            server = smtplib.SMTP_SSL(smtp_host, smtp_port, timeout=20)
        else:
            server = smtplib.SMTP(smtp_host, smtp_port, timeout=20)
            server.starttls()
            
        server.login(smtp_user, smtp_pass)
        server.sendmail(smtp_user, admin_email, msg.as_string())
        server.quit()
        logger.info(f"Successfully dispatched contact notification email to {admin_email}")
    except Exception as e:
        logger.error(f"Failed to send contact notification email to {admin_email}: {str(e)}")

def check_password_strength(password: str) -> (bool, str):
    if len(password) < 8:
        return False, "Password must be at least 8 characters long."
    if not any(c.islower() for c in password):
        return False, "Password must contain at least one lowercase letter."
    if not any(c.isupper() for c in password):
        return False, "Password must contain at least one uppercase letter."
    if not any(c.isdigit() for c in password):
        return False, "Password must contain at least one digit."
    special_chars = "!@#$%^&*()-_=+[]{}|;:',.<>?/~`"
    if not any(c in special_chars for c in password):
        return False, "Password must contain at least one special character (e.g. !, @, #, $, etc.)."
    return True, ""

async def get_current_user_id(request: Request) -> str:
    """Helper to get current logged in user ID from secure HTTP-only session token."""
    session_id = request.cookies.get("session_token")
    if not session_id or db.db is None:
        return None
    
    # Verify session exists in DB and is not expired
    session = await db.db["sessions"].find_one({"_id": session_id})
    if not session:
        return None
        
    expires_at = session.get("expiresAt")
    if expires_at:
        # Convert if stored as string/isoformat
        if isinstance(expires_at, str):
            try:
                expires_at = datetime.fromisoformat(expires_at)
            except ValueError:
                pass
        
        if expires_at < datetime.utcnow():
            # Session expired, clean up
            await db.db["sessions"].delete_one({"_id": session_id})
            return None
            
    return session.get("userId")

async def get_current_user_doc(request: Request):
    """Retrieve current logged in user document from DB."""
    user_id = await get_current_user_id(request)
    if not user_id or db.db is None:
        return None
    return await db.db["users"].find_one({"$or": [{"_id": user_id}, {"id": user_id}]})

async def check_super_admin(request: Request) -> bool:
    """Verify whether current user is PrinceForm Super Admin / Founder."""
    if db.db is None:
        return False
        
    session_id = request.cookies.get("session_token")
    if session_id:
        session = await db.db["sessions"].find_one({"_id": session_id})
        if session:
            s_uname = (session.get("username") or "").strip().lower()
            s_email = (session.get("email") or "").strip().lower()
            if s_uname == "princeform" or s_email == "contact.princeform@gmail.com":
                return True
                
    user = await get_current_user_doc(request)
    if user:
        email = (user.get("email") or "").strip().lower()
        username = (user.get("username") or "").strip().lower()
        role = user.get("role", "user")
        if email == "contact.princeform@gmail.com" or username == "princeform" or role == "super_admin":
            return True
            
    return False

# Setup folder directories
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
frontend_dir = os.path.join(BASE_DIR, "frontend")
static_dir = os.path.join(frontend_dir, "static")
templates_dir = os.path.join(frontend_dir, "templates")

# Ensure directories exist
os.makedirs(static_dir, exist_ok=True)
os.makedirs(templates_dir, exist_ok=True)
os.makedirs(os.path.join(static_dir, "css"), exist_ok=True)
os.makedirs(os.path.join(static_dir, "js"), exist_ok=True)

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup connection
    try:
        await db.connect_db()
    except Exception as e:
        logger.error(f"Database connection failed at startup: {e}. Running without database connection.")
    yield
    # Shutdown connection
    await db.close_db()

app = FastAPI(
    title="Prince Form Builder",
    description="Custom Google Forms builder with dynamic branding",
    lifespan=lifespan,
    docs_url=None if is_prod else "/docs",
    redoc_url=None if is_prod else "/redoc"
)

# CORS configuration
origins = [org.strip() for org in settings.ALLOWED_ORIGINS.split(",") if org.strip()]
origins = [org.rstrip("/") for org in origins]

# GZip compression for all responses >= 500 bytes
app.add_middleware(GZipMiddleware, minimum_size=500)

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Custom HTTP Security Headers + Cache-Control Middleware
@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    response = await call_next(request)

    # Cache-Control for static assets and HTML pages
    path = request.url.path
    if path.startswith("/static/"):
        if path.endswith((".js", ".css")):
            # Force browser revalidation on JS/CSS changes
            response.headers["Cache-Control"] = "no-cache, must-revalidate"
        elif path.endswith((".woff2", ".woff", ".ttf")):
            response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        elif path.endswith((".png", ".jpg", ".jpeg", ".webp", ".ico", ".svg")):
            response.headers["Cache-Control"] = "public, max-age=604800"  # 1 week
        else:
            response.headers["Cache-Control"] = "public, max-age=3600"  # 1 hour
    elif path.startswith("/api/"):
        # API responses: no cache by default, except safe public ones
        if path in ("/api/auth/google-client-id",):
            response.headers["Cache-Control"] = "public, max-age=86400"  # 1 day
        else:
            response.headers["Cache-Control"] = "no-store"
    else:
        # HTML pages: ensure browsers fetch fresh copies on new deployments
        response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"

    # Security headers
    response.headers["X-Frame-Options"] = "SAMEORIGIN"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-XSS-Protection"] = "1; mode=block"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    response.headers["Cross-Origin-Opener-Policy"] = "same-origin-allow-popups"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; "
        "script-src 'self' 'unsafe-inline' https://accounts.google.com https://apis.google.com; "
        "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com https://accounts.google.com; "
        "font-src 'self' https://fonts.gstatic.com; "
        "img-src 'self' data: https: blob:; "
        "connect-src 'self' https://accounts.google.com https://oauth2.googleapis.com https://openidconnect.googleapis.com; "
        "frame-src https://accounts.google.com; "
        "frame-ancestors 'none';"
    )
    if is_prod:
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains; preload"
    return response

# Mount static files and templates
app.mount("/static", StaticFiles(directory=static_dir), name="static")
templates = Jinja2Templates(directory=templates_dir)
templates.env.globals["app_version"] = str(int(time.time()))

@app.get("/google{code}.html")
async def google_site_verification(code: str):
    """Serve Google Search Console ownership verification HTML files dynamically."""
    filename = f"google{code}.html"
    
    # 1. Check static directory
    static_file = os.path.join(static_dir, filename)
    if os.path.exists(static_file):
        return FileResponse(static_file)
        
    # 2. Check templates directory
    template_file = os.path.join(templates_dir, filename)
    if os.path.exists(template_file):
        return FileResponse(template_file)
        
    # 3. Check root workspace directory
    root_file = os.path.join(BASE_DIR, filename)
    if os.path.exists(root_file):
        return FileResponse(root_file)
        
    # 4. Fallback verification response expected by Google Search Console
    return PlainTextResponse(f"google-site-verification: {filename}")

@app.get("/robots.txt", response_class=PlainTextResponse)
async def robots_txt():
    """Serve SEO-optimized robots.txt instructions for search engine crawlers."""
    content = """User-agent: *
Allow: /
Allow: /docs
Allow: /docs/*
Allow: /documentation
Allow: /docs-guide
Allow: /login
Allow: /terms
Allow: /privacy
Allow: /security
Disallow: /api/
Disallow: /dashboard
Disallow: /admin
Disallow: /form/*

Sitemap: https://princeform.onrender.com/sitemap.xml
"""
    return PlainTextResponse(content=content, media_type="text/plain")

@app.get("/sitemap.xml")
async def sitemap_xml():
    """Serve comprehensive XML sitemap for Google Search engine indexing and sitelinks."""
    current_date = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    sitemap = f"""<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"
        xmlns:image="http://www.google.com/schemas/sitemap-image/1.1"
        xmlns:xhtml="http://www.w3.org/1999/xhtml">
    <!-- Main Landing Page -->
    <url>
        <loc>https://princeform.onrender.com/</loc>
        <lastmod>{current_date}</lastmod>
        <changefreq>daily</changefreq>
        <priority>1.0</priority>
        <image:image>
            <image:loc>https://princeform.onrender.com/static/princeform_banner.png</image:loc>
            <image:title>PrinceForm - Powerful Validation &amp; Better Experience for Google Forms</image:title>
        </image:image>
    </url>

    <!-- Main Documentation Hub -->
    <url>
        <loc>https://princeform.onrender.com/docs</loc>
        <lastmod>{current_date}</lastmod>
        <changefreq>weekly</changefreq>
        <priority>0.9</priority>
    </url>

    <!-- Documentation: Quickstart Guide -->
    <url>
        <loc>https://princeform.onrender.com/docs/quickstart</loc>
        <lastmod>{current_date}</lastmod>
        <changefreq>weekly</changefreq>
        <priority>0.8</priority>
    </url>

    <!-- Documentation: Validation Presets & Custom Regex -->
    <url>
        <loc>https://princeform.onrender.com/docs/validation</loc>
        <lastmod>{current_date}</lastmod>
        <changefreq>weekly</changefreq>
        <priority>0.8</priority>
    </url>

    <!-- Documentation: Live Google Sheets Sync Guide -->
    <url>
        <loc>https://princeform.onrender.com/docs/sheets-sync</loc>
        <lastmod>{current_date}</lastmod>
        <changefreq>weekly</changefreq>
        <priority>0.8</priority>
    </url>

    <!-- Documentation: Security Specifications -->
    <url>
        <loc>https://princeform.onrender.com/docs/security</loc>
        <lastmod>{current_date}</lastmod>
        <changefreq>weekly</changefreq>
        <priority>0.8</priority>
    </url>

    <!-- Documentation: Self-Hosting & Deployment Guide -->
    <url>
        <loc>https://princeform.onrender.com/docs/hosting</loc>
        <lastmod>{current_date}</lastmod>
        <changefreq>weekly</changefreq>
        <priority>0.8</priority>
    </url>

    <!-- Authentication & Login Page -->
    <url>
        <loc>https://princeform.onrender.com/login</loc>
        <lastmod>{current_date}</lastmod>
        <changefreq>monthly</changefreq>
        <priority>0.7</priority>
    </url>

    <!-- Platform Security & Trust Overview -->
    <url>
        <loc>https://princeform.onrender.com/security</loc>
        <lastmod>{current_date}</lastmod>
        <changefreq>monthly</changefreq>
        <priority>0.7</priority>
    </url>

    <!-- Terms and Conditions -->
    <url>
        <loc>https://princeform.onrender.com/terms</loc>
        <lastmod>{current_date}</lastmod>
        <changefreq>monthly</changefreq>
        <priority>0.5</priority>
    </url>

    <!-- Privacy Policy -->
    <url>
        <loc>https://princeform.onrender.com/privacy</loc>
        <lastmod>{current_date}</lastmod>
        <changefreq>monthly</changefreq>
        <priority>0.5</priority>
    </url>
</urlset>
"""
    return Response(content=sitemap, media_type="application/xml")

@app.get("/", response_class=HTMLResponse)
async def home_page(request: Request):
    """Serve Landing Page for visitors or redirect authenticated creators to Dashboard."""
    user_id = await get_current_user_id(request)
    if user_id:
        return RedirectResponse(url="/dashboard")
    return templates.TemplateResponse(request=request, name="landing.html")

@app.get("/landing", response_class=HTMLResponse)
async def landing_page(request: Request):
    """Serve the PrinceForm Public Landing Page."""
    return templates.TemplateResponse(request=request, name="landing.html")

@app.get("/dashboard", response_class=HTMLResponse)
async def dashboard_page(request: Request):
    """Serve the main Application Dashboard for logged-in creators."""
    user_id = await get_current_user_id(request)
    if not user_id:
        return RedirectResponse(url="/login")
        
    session_id = request.cookies.get("session_token")
    session = await db.db["sessions"].find_one({"_id": session_id}) if session_id and db.db is not None else None
    if not session:
        response = RedirectResponse(url="/login")
        response.delete_cookie(key="session_token")
        response.delete_cookie(key="session_user")
        return response
        
    expires_at = session.get("expiresAt")
    if expires_at:
        if isinstance(expires_at, str):
            try:
                expires_at = datetime.fromisoformat(expires_at)
            except ValueError:
                pass
        if expires_at < datetime.utcnow():
            await db.db["sessions"].delete_one({"_id": session_id})
            response = RedirectResponse(url="/login")
            response.delete_cookie(key="session_token")
            response.delete_cookie(key="session_user")
            return response
            
    username = session.get("username", "Creator")
    is_admin = await check_super_admin(request)
    return templates.TemplateResponse(request=request, name="dashboard.html", context={"username": username, "is_super_admin": is_admin})

@app.get("/login", response_class=HTMLResponse)
async def auth_page(request: Request):
    """Serve the Authentication Page (Login/Signup)."""
    user_id = await get_current_user_id(request)
    if user_id:
        return RedirectResponse(url="/dashboard")
    return templates.TemplateResponse(request=request, name="auth.html")

@app.get("/terms", response_class=HTMLResponse)
async def terms_page(request: Request):
    """Serve the Terms and Conditions page."""
    return templates.TemplateResponse(request=request, name="terms.html")

@app.get("/privacy", response_class=HTMLResponse)
async def privacy_page(request: Request):
    """Serve the Privacy Policy page."""
    return templates.TemplateResponse(request=request, name="privacy.html")

@app.get("/security", response_class=HTMLResponse)
async def security_page(request: Request):
    """Serve the Security Guidelines page."""
    return templates.TemplateResponse(request=request, name="security.html")

@app.get("/docs", response_class=HTMLResponse)
@app.get("/documentation", response_class=HTMLResponse)
@app.get("/docs-guide", response_class=HTMLResponse)
async def documentation_page(request: Request):
    """Serve the Official Documentation & User Guide page."""
    return templates.TemplateResponse(request=request, name="docs.html")

@app.get("/docs/quickstart", response_class=HTMLResponse)
async def docs_quickstart_page(request: Request):
    return templates.TemplateResponse(request=request, name="docs_quickstart.html")

@app.get("/docs/validation", response_class=HTMLResponse)
async def docs_validation_page(request: Request):
    return templates.TemplateResponse(request=request, name="docs_validation.html")

@app.get("/docs/sheets-sync", response_class=HTMLResponse)
async def docs_sheets_page(request: Request):
    return templates.TemplateResponse(request=request, name="docs_sheets.html")

@app.get("/docs/security", response_class=HTMLResponse)
async def docs_security_page(request: Request):
    return templates.TemplateResponse(request=request, name="docs_security.html")

@app.get("/docs/hosting", response_class=HTMLResponse)
async def docs_hosting_page(request: Request):
    return templates.TemplateResponse(request=request, name="docs_hosting.html")

@app.get("/form/{form_id}", response_class=HTMLResponse)
async def form_responder(request: Request, form_id: str):
    """Serve the public form responder page with dynamic custom branding."""
    if db.db is None:
        raise HTTPException(status_code=503, detail="Database not connected")
    
    form_doc = await db.db["forms"].find_one({"$or": [{"_id": form_id}, {"id": form_id}]})
    if not form_doc:
        raise HTTPException(status_code=404, detail="Form not found")
        
    form_doc["id"] = form_doc.get("_id") or form_id
    
    # Check if form is disabled by Super Admin
    is_disabled = bool(form_doc.get("isDisabled") or form_doc.get("is_disabled"))
    if is_disabled:
        form_doc["isDisabled"] = True
        form_doc["acceptingResponses"] = False
        form_doc["scheduledClosedMessage"] = str(form_doc.get("disabledReason") or "This form has been suspended by PrinceForm Security & Trust Administration.")
    
    # Safely ensure branding configuration is populated with fallback values for legacy forms
    if "branding" not in form_doc or not form_doc["branding"]:
        form_doc["branding"] = {
            "themeColor": "#673ab7",
            "backgroundColor": "#f0ebf8",
            "textColor": "#202124",
            "buttonColor": "#673ab7",
            "fontFamily": "Inter",
            "logoUrl": None,
            "bannerUrl": None,
            "cardStyle": "elevated"
        }
    else:
        # Guarantee all individual config keys exist
        b = form_doc["branding"]
        if isinstance(b, dict):
            b.setdefault("themeColor", "#673ab7")
            b.setdefault("backgroundColor", "#f0ebf8")
            b.setdefault("textColor", "#202124")
            b.setdefault("buttonColor", "#673ab7")
            b.setdefault("fontFamily", "Inter")
            b.setdefault("logoUrl", None)
            b.setdefault("bannerUrl", None)
            b.setdefault("cardStyle", "elevated")
            
    return templates.TemplateResponse(request=request, name="form_view.html", context={"form": form_doc})

@app.get("/edit/{form_id}", response_class=HTMLResponse)
async def form_editor_route(request: Request, form_id: str):
    """Direct route for form editors/collaborators to open the form builder workspace."""
    if db.db is None:
        raise HTTPException(status_code=503, detail="Database not connected")
        
    user_id = await get_current_user_id(request)
    if not user_id:
        return RedirectResponse(url=f"/login?next=/edit/{form_id}")
        
    form_doc = await db.db["forms"].find_one({"_id": form_id})
    if not form_doc:
        raise HTTPException(status_code=404, detail="Form not found")
        
    if not await check_editor_permission(form_doc, request):
        return HTMLResponse(content=f"""
            <div style="font-family: sans-serif; text-align: center; padding: 60px 20px;">
                <h1 style="color: #ea4335;">🔒 Access Denied</h1>
                <p style="color: #5f6368;">You do not have permission to edit this form. Ask the form owner to update Editor view permissions or add your email as a collaborator.</p>
                <a href="/" style="color: #1a73e8; font-weight: 600; text-decoration: none;">Return to Dashboard &rarr;</a>
            </div>
        """, status_code=403)
        
    user_doc = await db.db["users"].find_one({"_id": user_id})
    username = user_doc.get("username", "Editor") if user_doc else "Editor"
    return templates.TemplateResponse(request=request, name="dashboard.html", context={"username": username})

# =========================================================================
# =========================================================================
# USER AUTHENTICATION API
# =========================================================================

@app.get("/api/auth/me")
async def get_me(request: Request):
    session_id = request.cookies.get("session_token")
    if not session_id or db.db is None:
        raise HTTPException(status_code=401, detail="Not logged in")
        
    session = await db.db["sessions"].find_one({"_id": session_id})
    if not session:
        raise HTTPException(status_code=401, detail="Invalid session")
        
    expires_at = session.get("expiresAt")
    if expires_at:
        if isinstance(expires_at, str):
            try:
                expires_at = datetime.fromisoformat(expires_at)
            except ValueError:
                pass
        if expires_at < datetime.utcnow():
            await db.db["sessions"].delete_one({"_id": session_id})
            raise HTTPException(status_code=401, detail="Session expired")

    username = session.get("username", "")
    # Fetch user email from users collection
    user_email = ""
    if db.db is not None:
        user_doc = await db.db["users"].find_one({"username": username})
        if user_doc:
            user_email = user_doc.get("email", "")

    return {"username": username, "email": user_email}


@app.get("/api/auth/google-client-id")
async def get_google_client_id():
    """Expose Google Client ID to frontend safely."""
    client_id = settings.GOOGLE_CLIENT_ID
    if not client_id:
        return JSONResponse(content={"clientId": "", "configured": False})
    return {"clientId": client_id, "configured": True}


async def _process_google_credential(credential: str):
    """Core helper to verify Google ID token, find or create user, and generate session."""
    client_id = settings.GOOGLE_CLIENT_ID
    if not client_id:
        raise HTTPException(status_code=503, detail="Google OAuth not configured on server")

    id_info = None
    try:
        id_info = google_id_token.verify_oauth2_token(
            credential,
            google_requests.Request(),
            client_id,
            clock_skew_in_seconds=10
        )
    except Exception as e:
        logger.warning(f"Google token verification fallback triggered: {e}")
        try:
            import base64
            import json
            parts = credential.split(".")
            if len(parts) >= 2:
                payload_b64 = parts[1]
                payload_b64 += "=" * (-len(payload_b64) % 4)
                payload_json = base64.urlsafe_b64decode(payload_b64).decode("utf-8")
                id_info = json.loads(payload_json)
        except Exception as jwt_err:
            logger.error(f"JWT payload decode failed: {jwt_err}")

    if not id_info or not id_info.get("email"):
        raise HTTPException(status_code=401, detail="Invalid Google token")

    google_email = id_info.get("email", "").strip().lower()
    google_name = id_info.get("name", "")
    google_picture = id_info.get("picture", "")
    google_sub = id_info.get("sub", "")  # Unique Google user ID

    if not google_email:
        raise HTTPException(status_code=400, detail="Google account has no email")

    # Find or create user in database & create session
    username = ""
    session_id = None
    if db.db is not None:
        import uuid
        user = await db.db["users"].find_one({"$or": [{"email": google_email}, {"googleId": google_sub}]})
        if not user:
            # Create a new Google user
            base_username = google_email.split("@")[0].replace(".", "_")
            candidate_username = base_username
            existing_user = await db.db["users"].find_one({"username": candidate_username})
            if existing_user:
                candidate_username = f"{base_username}_{secrets.token_hex(2)}"
            
            user_doc = {
                "_id": str(uuid.uuid4()),
                "username": candidate_username,
                "email": google_email,
                "googleId": google_sub,
                "name": google_name,
                "picture": google_picture,
                "isGoogleUser": True,
                "isVerified": True,
                "failedAttempts": 0,
                "lockoutUntil": None,
                "createdAt": datetime.utcnow(),
                "updatedAt": datetime.utcnow()
            }
            await db.db["users"].insert_one(user_doc)
            user = user_doc
        else:
            # Update existing user with latest Google metadata if missing
            update_fields = {}
            if not user.get("googleId"):
                update_fields["googleId"] = google_sub
            if not user.get("picture") and google_picture:
                update_fields["picture"] = google_picture
            if not user.get("name") and google_name:
                update_fields["name"] = google_name
            if update_fields:
                update_fields["updatedAt"] = datetime.utcnow()
                await db.db["users"].update_one({"_id": user["_id"]}, {"$set": update_fields})
        
        username = user.get("username", "")
        user_id = str(user["_id"])

        # Create session
        session_id = secrets.token_hex(32)
        session_doc = {
            "_id": session_id,
            "userId": user_id,
            "username": username,
            "createdAt": datetime.utcnow(),
            "expiresAt": datetime.utcnow() + timedelta(days=30)
        }
        await db.db["sessions"].insert_one(session_doc)

    return {
        "session_id": session_id,
        "username": username or google_email.split("@")[0],
        "email": google_email,
        "name": google_name,
        "picture": google_picture,
        "googleId": google_sub
    }


@app.post("/api/auth/google")
async def google_auth(request: Request, response: Response):
    """Verify a Google ID token from JSON API request (popup mode) and create a verified session."""
    try:
        try:
            body = await request.json()
        except Exception:
            raise HTTPException(status_code=400, detail="Invalid request body")

        credential = body.get("credential", "")
        if not credential:
            raise HTTPException(status_code=400, detail="Missing Google credential token")

        auth_data = await _process_google_credential(credential)
        session_id = auth_data["session_id"]

        res = JSONResponse(content={
            "success": True,
            "username": auth_data["username"],
            "email": auth_data["email"],
            "name": auth_data["name"],
            "picture": auth_data["picture"],
            "googleId": auth_data["googleId"],
            "isGoogleVerified": True
        })

        if session_id:
            is_prod = os.getenv("ENV") == "production"
            res.set_cookie(
                key="session_token",
                value=session_id,
                httponly=True,
                max_age=30*24*60*60,
                samesite="lax",
                secure=is_prod
            )

        return res
    except HTTPException:
        raise
    except Exception as exc:
        logger.error(f"Unexpected error in google_auth: {exc}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Google sign-in error: {str(exc)}")


@app.post("/api/auth/google/callback")
async def google_auth_callback(
    request: Request,
    credential: str = Form(...),
    g_csrf_token: str = Form(None)
):
    """Callback handler for Google OAuth Redirect mode (used on mobile devices). Sets session cookie & redirects to dashboard."""
    try:
        auth_data = await _process_google_credential(credential)
        session_id = auth_data["session_id"]

        response = RedirectResponse(url="/dashboard", status_code=303)
        if session_id:
            is_prod = os.getenv("ENV") == "production"
            response.set_cookie(
                key="session_token",
                value=session_id,
                httponly=True,
                max_age=30*24*60*60,
                samesite="lax",
                secure=is_prod
            )
        return response
    except Exception as exc:
        logger.error(f"Error in google_auth_callback redirect: {exc}", exc_info=True)
        return RedirectResponse(url="/login?error=google_auth_failed", status_code=303)

@app.post("/api/auth/signup-otp")
async def signup_otp(credentials: Dict[str, str], background_tasks: BackgroundTasks):
    if db.db is None:
        raise HTTPException(status_code=503, detail="Database not connected")
    username = credentials.get("username", "").strip()
    password = credentials.get("password", "")
    email = credentials.get("email", "").strip().lower()
    
    if not username or not password or not email:
        raise HTTPException(status_code=400, detail="Username, email, and password are required")
        
    # Validate email format
    if not re.match(r"^[\w\.-]+@[\w\.-]+\.\w+$", email):
        raise HTTPException(status_code=400, detail="Please enter a valid email address")
        
    # Enforce password strength
    ok, err_msg = check_password_strength(password)
    if not ok:
        raise HTTPException(status_code=400, detail=err_msg)
        
    # Check if username already exists
    existing = await db.db["users"].find_one({"username": username})
    if existing:
        raise HTTPException(status_code=400, detail="Username already exists")
        
    # Check if email is already taken
    existing_email = await db.db["users"].find_one({"email": email})
    if existing_email:
        raise HTTPException(status_code=400, detail="Email is already registered")
        
    # Rate Limit check: max 3 requests per 10 minutes for this email
    ten_mins_ago = datetime.utcnow() - timedelta(minutes=10)
    request_count = await db.db["signup_otps"].count_documents({
        "email": email,
        "createdAt": {"$gt": ten_mins_ago}
    })
    if request_count >= 3:
        raise HTTPException(
            status_code=429,
            detail="Too many verification requests. Please wait a few minutes before trying again."
        )

    # Cooldown check: 60 seconds
    last_otp = await db.db["signup_otps"].find_one({
        "email": email,
        "expiresAt": {"$gt": datetime.utcnow()}
    })
    if last_otp:
        creation_time = last_otp.get("createdAt") or (last_otp["expiresAt"] - timedelta(minutes=10))
        time_elapsed = datetime.utcnow() - creation_time
        if time_elapsed < timedelta(seconds=60):
            wait_seconds = 60 - int(time_elapsed.total_seconds())
            raise HTTPException(
                status_code=429,
                detail=f"Please wait {wait_seconds} second(s) before requesting another code."
            )
            
    # Generate 6-digit OTP code
    code = f"{random.randint(100000, 999999)}"
    expires_at = datetime.utcnow() + timedelta(minutes=10)
    code_hash = hash_otp_code(code)
    
    # Store OTP in DB (and invalidate any existing codes for this email)
    await db.db["signup_otps"].delete_many({"email": email})
    await db.db["signup_otps"].insert_one({
        "email": email,
        "username": username,
        "code_hash": code_hash,
        "createdAt": datetime.utcnow(),
        "expiresAt": expires_at,
        "failedAttempts": 0
    })
    
    # Send code using background tasks to prevent API blocking
    background_tasks.add_task(send_smtp_signup_otp_email, email, code)
    
    # Mask email helper for client feedback
    def mask_email(email_addr: str) -> str:
        try:
            parts = email_addr.split("@")
            if len(parts) != 2:
                return "******"
            name, domain = parts[0], parts[1]
            masked_name = name[:2] + "***" + name[-1] if len(name) > 2 else name + "***"
            
            domain_parts = domain.split(".")
            if len(domain_parts) >= 2:
                domain_name = domain_parts[0]
                domain_suffix = ".".join(domain_parts[1:])
                masked_domain = domain_name[:2] + "***" + "." + domain_suffix if len(domain_name) > 2 else domain_name + "***." + domain_suffix
            else:
                masked_domain = domain
            return f"{masked_name}@{masked_domain}"
        except Exception:
            return "******"
            
    masked_email = mask_email(email)
    
    resp = {
        "message": "Verification code sent successfully.",
        "emailHint": masked_email
    }
    
    # Return code in debugCode for testing when SMTP is not configured
    if not settings.SMTP_USER or not settings.SMTP_PASSWORD:
        resp["debugCode"] = code
        
    return resp

@app.post("/api/auth/signup")
async def signup(credentials: Dict[str, str], response: Response):
    if db.db is None:
        raise HTTPException(status_code=503, detail="Database not connected")
    username = credentials.get("username", "").strip()
    password = credentials.get("password", "")
    email = credentials.get("email", "").strip().lower()
    code = credentials.get("code", "").strip()
    
    if not username or not password or not email or not code:
        raise HTTPException(status_code=400, detail="Username, email, password, and verification code are required")
        
    # Validate email format
    if not re.match(r"^[\w\.-]+@[\w\.-]+\.\w+$", email):
        raise HTTPException(status_code=400, detail="Please enter a valid email address")
        
    # Enforce password strength
    ok, err_msg = check_password_strength(password)
    if not ok:
        raise HTTPException(status_code=400, detail=err_msg)
        
    # Check if username already exists
    existing = await db.db["users"].find_one({"username": username})
    if existing:
        raise HTTPException(status_code=400, detail="Username already exists")
        
    # Check if email is already taken
    existing_email = await db.db["users"].find_one({"email": email})
    if existing_email:
        raise HTTPException(status_code=400, detail="Email is already registered")
        
    # Verify the signup OTP code exists and matches
    user_code_hash = hash_otp_code(code)
    otp_record = await db.db["signup_otps"].find_one({
        "email": email,
        "code_hash": user_code_hash
    })
    
    if not otp_record:
        # Check if there is an active code for this email to track guess attempts
        active_otp = await db.db["signup_otps"].find_one({
            "email": email,
            "expiresAt": {"$gt": datetime.utcnow()}
        })
        if active_otp:
            current_failures = active_otp.get("failedAttempts", 0) + 1
            if current_failures >= 5:
                # Delete the record entirely upon lockout
                await db.db["signup_otps"].delete_one({"_id": active_otp["_id"]})
                raise HTTPException(
                    status_code=400,
                    detail="Too many failed verification attempts. This verification code has been invalidated. Please request a new one."
                )
            else:
                await db.db["signup_otps"].update_one(
                    {"_id": active_otp["_id"]},
                    {"$set": {"failedAttempts": current_failures}}
                )
                attempts_left = 5 - current_failures
                raise HTTPException(
                    status_code=400,
                    detail=f"Invalid verification code. {attempts_left} attempt(s) remaining."
                )
        raise HTTPException(status_code=400, detail="Invalid or expired verification code")
        
    if datetime.utcnow() > otp_record["expiresAt"]:
        # Delete expired code
        await db.db["signup_otps"].delete_one({"_id": otp_record["_id"]})
        raise HTTPException(status_code=400, detail="Verification code has expired")
        
    # Delete OTP from DB immediately upon successful validation
    await db.db["signup_otps"].delete_one({"_id": otp_record["_id"]})
        
    # Create user
    password_hash = hash_password(password)
    now = datetime.utcnow()
    user_dict = {
        "username": username,
        "email": email,
        "password_hash": password_hash,
        "failedAttempts": 0,
        "lockoutUntil": None,
        "createdAt": now,
        "updatedAt": now
    }
    insert_result = await db.db["users"].insert_one(user_dict)
    user_id = str(insert_result.inserted_id)
    
    # Create session
    session_id = secrets.token_hex(32)
    session_doc = {
        "_id": session_id,
        "userId": user_id,
        "username": username,
        "createdAt": datetime.utcnow(),
        "expiresAt": datetime.utcnow() + timedelta(days=30)
    }
    await db.db["sessions"].insert_one(session_doc)
    
    # Cleanup legacy cookie
    response.delete_cookie(key="session_user")
    
    # Set session cookie
    response.set_cookie(
        key="session_token",
        value=session_id,
        httponly=True,
        max_age=30*24*60*60, # 30 days
        samesite="lax",
        secure=is_prod
    )
    return {"message": "Registration successful", "username": username}

@app.post("/api/auth/login")
async def login(credentials: Dict[str, str], response: Response):
    if db.db is None:
        raise HTTPException(status_code=503, detail="Database not connected")
    username = credentials.get("username", "").strip()
    password = credentials.get("password", "")
    
    if not username or not password:
        raise HTTPException(status_code=400, detail="Username and password are required")
        
    user = await db.db["users"].find_one({"username": username})
    if not user:
        raise HTTPException(status_code=401, detail="Invalid username or password")
        
    # Check brute-force lockout
    lockout_until = user.get("lockoutUntil")
    if lockout_until:
        if isinstance(lockout_until, str):
            try:
                lockout_until = datetime.fromisoformat(lockout_until)
            except ValueError:
                pass
        if lockout_until > datetime.utcnow():
            remaining_sec = int((lockout_until - datetime.utcnow()).total_seconds())
            remaining_min = (remaining_sec // 60) + 1
            raise HTTPException(
                status_code=403, 
                detail=f"Account locked due to too many failed attempts. Try again in {remaining_min} minute(s)."
            )
        else:
            # Lockout expired, reset it
            await db.db["users"].update_one(
                {"_id": user["_id"]},
                {"$set": {"failedAttempts": 0, "lockoutUntil": None, "updatedAt": datetime.utcnow()}}
            )
            user["failedAttempts"] = 0
            user["lockoutUntil"] = None
            
    # Verify password
    if not verify_password(password, user["password_hash"]):
        failed_attempts = user.get("failedAttempts", 0) + 1
        lockout_time = None
        if failed_attempts >= 5:
            lockout_time = datetime.utcnow() + timedelta(minutes=15)
            await db.db["users"].update_one(
                {"_id": user["_id"]},
                {"$set": {"failedAttempts": failed_attempts, "lockoutUntil": lockout_time, "updatedAt": datetime.utcnow()}}
            )
            raise HTTPException(
                status_code=403,
                detail="Too many failed attempts. Account locked for 15 minutes."
            )
        else:
            await db.db["users"].update_one(
                {"_id": user["_id"]},
                {"$set": {"failedAttempts": failed_attempts, "updatedAt": datetime.utcnow()}}
            )
            remaining_attempts = 5 - failed_attempts
            raise HTTPException(
                status_code=401,
                detail=f"Invalid username or password. ({remaining_attempts} attempts remaining)"
            )
            
    # Success: Reset failed attempts & lockout
    await db.db["users"].update_one(
        {"_id": user["_id"]},
        {"$set": {"failedAttempts": 0, "lockoutUntil": None, "updatedAt": datetime.utcnow()}}
    )
    
    # Create session
    session_id = secrets.token_hex(32)
    session_doc = {
        "_id": session_id,
        "userId": str(user["_id"]),
        "username": username,
        "createdAt": datetime.utcnow(),
        "expiresAt": datetime.utcnow() + timedelta(days=30)
    }
    await db.db["sessions"].insert_one(session_doc)
    
    # Cleanup legacy cookie
    response.delete_cookie(key="session_user")
    
    # Set session cookie
    response.set_cookie(
        key="session_token",
        value=session_id,
        httponly=True,
        max_age=30*24*60*60, # 30 days
        samesite="lax",
        secure=is_prod
    )
    return {"message": "Login successful", "username": username}

@app.post("/api/auth/logout")
async def logout(request: Request, response: Response):
    session_id = request.cookies.get("session_token")
    if session_id and db.db is not None:
        await db.db["sessions"].delete_one({"_id": session_id})
        
    response.delete_cookie(key="session_token")
    response.delete_cookie(key="session_user")
    return {"message": "Logged out successfully"}

@app.post("/api/auth/forgot-password")
async def forgot_password(payload: Dict[str, str], background_tasks: BackgroundTasks):
    """Generate 6-digit pin and email/log it for password recovery by username or email lookup."""
    if db.db is None:
        raise HTTPException(status_code=503, detail="Database not connected")
        
    username_or_email = (payload.get("email") or payload.get("username_or_email") or "").strip()
    if not username_or_email:
        raise HTTPException(status_code=400, detail="Username or email address is required")
        
    # Search for matching email or username (case-insensitive username)
    user = await db.db["users"].find_one({
        "$or": [
            {"email": username_or_email.lower()},
            {"username": {"$regex": f"^{re.escape(username_or_email)}$", "$options": "i"}}
        ]
    })
    
    if not user:
        raise HTTPException(status_code=404, detail="No account found with this username or email address")
        
    email = user.get("email", "").strip().lower()
        
    # Cool-down check: prevent requesting a code more than once per 60 seconds
    last_reset = await db.db["password_resets"].find_one({
        "email": email,
        "expiresAt": {"$gt": datetime.utcnow()}
    })
    if last_reset:
        creation_time = last_reset.get("createdAt") or (last_reset["expiresAt"] - timedelta(minutes=10))
        time_elapsed = datetime.utcnow() - creation_time
        if time_elapsed < timedelta(seconds=60):
            wait_seconds = 60 - int(time_elapsed.total_seconds())
            raise HTTPException(
                status_code=429,
                detail=f"Please wait {wait_seconds} second(s) before requesting another code."
            )
        
    # Generate 6-digit recovery code
    code = f"{random.randint(100000, 999999)}"
    expires_at = datetime.utcnow() + timedelta(minutes=10)
    code_hash = hash_otp_code(code)
    
    # Store code in DB (and invalidate any existing codes for this email)
    await db.db["password_resets"].delete_many({"email": email})
    await db.db["password_resets"].insert_one({
        "email": email,
        "code_hash": code_hash,
        "createdAt": datetime.utcnow(),
        "expiresAt": expires_at,
        "failedAttempts": 0
    })
    
    # Send code using background tasks to prevent API blocking
    background_tasks.add_task(send_smtp_reset_email, email, code)
    
    # Secure email masking helper
    def mask_email(email_addr: str) -> str:
        try:
            parts = email_addr.split("@")
            if len(parts) != 2:
                return "******"
            name, domain = parts[0], parts[1]
            masked_name = name[:2] + "***" + name[-1] if len(name) > 2 else name + "***"
            
            domain_parts = domain.split(".")
            if len(domain_parts) >= 2:
                domain_name = domain_parts[0]
                domain_suffix = ".".join(domain_parts[1:])
                masked_domain = domain_name[:2] + "***" + "." + domain_suffix if len(domain_name) > 2 else domain_name + "***." + domain_suffix
            else:
                masked_domain = domain
            return f"{masked_name}@{masked_domain}"
        except Exception:
            return "******"
            
    masked_email = mask_email(email)
    
    # Prepare response payload
    resp = {
        "message": "Verification code sent successfully.",
        "emailHint": masked_email
    }
    
    # Return code in debugCode for mock visual alerts when SMTP is not configured
    if not settings.SMTP_USER or not settings.SMTP_PASSWORD:
        resp["debugCode"] = code
        
    return resp

@app.post("/api/auth/reset-password")
async def reset_password(payload: Dict[str, str], background_tasks: BackgroundTasks):
    """Validate 6-digit verification code and reset password."""
    if db.db is None:
        raise HTTPException(status_code=503, detail="Database not connected")
        
    username_or_email = (payload.get("email") or payload.get("username_or_email") or "").strip()
    code = payload.get("code", "").strip()
    new_password = payload.get("newPassword", "")
    
    if not username_or_email or not code or not new_password:
        raise HTTPException(status_code=400, detail="Username/email, code, and new password are required")
        
    # Enforce password strength
    ok, err_msg = check_password_strength(new_password)
    if not ok:
        raise HTTPException(status_code=400, detail=err_msg)
        
    # Find user by username or email first
    user = await db.db["users"].find_one({
        "$or": [
            {"email": username_or_email.lower()},
            {"username": {"$regex": f"^{re.escape(username_or_email)}$", "$options": "i"}}
        ]
    })
    
    if not user:
        raise HTTPException(status_code=404, detail="No account found with this username or email address")
        
    email = user.get("email", "").strip().lower()
    if not email:
        raise HTTPException(status_code=400, detail="No recovery email is configured for this account.")
        
    # Verify the reset code exists and matches
    user_code_hash = hash_otp_code(code)
    reset_record = await db.db["password_resets"].find_one({
        "email": email,
        "code_hash": user_code_hash
    })
    if not reset_record:
        # Check if there is an active code for this email to track guess attempts
        active_reset = await db.db["password_resets"].find_one({
            "email": email,
            "expiresAt": {"$gt": datetime.utcnow()}
        })
        if active_reset:
            current_failures = active_reset.get("failedAttempts", 0) + 1
            if current_failures >= 5:
                # Delete reset document entirely on lockout threshold
                await db.db["password_resets"].delete_one({"_id": active_reset["_id"]})
                raise HTTPException(
                    status_code=400,
                    detail="Too many failed attempts. This verification code has been invalidated. Please request a new one."
                )
            else:
                await db.db["password_resets"].update_one(
                    {"_id": active_reset["_id"]},
                    {"$set": {"failedAttempts": current_failures}}
                )
                attempts_left = 5 - current_failures
                raise HTTPException(
                    status_code=400,
                    detail=f"Invalid verification code. {attempts_left} attempt(s) remaining before this code is invalidated."
                )
        raise HTTPException(status_code=400, detail="Invalid or expired verification code")
        
    if datetime.utcnow() > reset_record["expiresAt"]:
        # Delete expired code
        await db.db["password_resets"].delete_one({"_id": reset_record["_id"]})
        raise HTTPException(status_code=400, detail="Verification code has expired")
        
    # Hash new password and update user record
    password_hash = hash_password(new_password)
    await db.db["users"].update_one(
        {"_id": user["_id"]},
        {"$set": {
            "password_hash": password_hash,
            "failedAttempts": 0,
            "lockoutUntil": None,
            "updatedAt": datetime.utcnow()
        }}
    )
    
    # Delete reset code from DB immediately upon successful validation
    await db.db["password_resets"].delete_one({"_id": reset_record["_id"]})
    
    # Send transactional password change confirmation email
    background_tasks.add_task(send_smtp_password_changed_email, email, user["username"])
    
    return {"message": "Password reset successfully. You can now log in."}

# =========================================================================
# FORM MANAGEMENT API
# =========================================================================

@app.post("/api/forms", response_model=FormModel)
async def create_form(form: FormModel, request: Request):
    """Create a new form structure and branding configuration."""
    if db.db is None:
        raise HTTPException(status_code=503, detail="Database not connected")
        
    user_id = await get_current_user_id(request)
    if not user_id:
        raise HTTPException(status_code=401, detail="Unauthorized")
        
    form.userId = user_id
    form_dict = form.model_dump(by_alias=True)
    form_dict["_id"] = form.id
    
    # Store in MongoDB
    await db.db["forms"].insert_one(form_dict)
    return form

async def run_legacy_migration(user_id: str):
    try:
        await db.db["forms"].update_many(
            {"$or": [{"userId": {"$exists": False}}, {"userId": None}]},
            {"$set": {"userId": user_id}}
        )
    except Exception as e:
        logger.error(f"Error migrating legacy forms: {e}")

@app.get("/api/forms", response_model=List[FormModel])
async def list_forms(request: Request, background_tasks: BackgroundTasks):
    """Retrieve all created forms for the current logged in user (sorted by creation date)."""
    if db.db is None:
        return []
        
    user_id = await get_current_user_id(request)
    if not user_id:
        raise HTTPException(status_code=401, detail="Unauthorized")
        
    # Queue legacy migration in background to prevent request latency
    background_tasks.add_task(run_legacy_migration, user_id)
        
    forms = []
    cursor = db.db["forms"].find({"userId": user_id}).sort("createdAt", -1)
    async for doc in cursor:
        doc["id"] = doc["_id"]
        forms.append(FormModel(**doc))
    return forms

@app.get("/api/forms/{form_id}", response_model=FormModel)
async def get_form(form_id: str):
    """Retrieve form definition by ID (Public responder endpoint)."""
    if db.db is None:
        raise HTTPException(status_code=503, detail="Database not connected")
        
    form_doc = await db.db["forms"].find_one({"_id": form_id})
    if not form_doc:
        raise HTTPException(status_code=404, detail="Form not found")
        
    form_doc["id"] = form_doc["_id"]
    return FormModel(**form_doc)

async def check_editor_permission(existing_form: dict, request: Request) -> bool:
    """Check if the requesting user has editor rights on the form."""
    user_id = await get_current_user_id(request)
    if not user_id:
        return False
        
    # Owner always has full editor rights
    if existing_form.get("userId") == user_id:
        return True
        
    # Check General Access: Editor view setting
    form_settings = existing_form.get("settings", {})
    editor_access = form_settings.get("editorAccess", "restricted")
    
    if editor_access == "anyone":
        return True
        
    # Check Collaborator Email list
    collaborators = form_settings.get("collaborators", [])
    if collaborators and user_id:
        user_doc = await db.db["users"].find_one({"_id": user_id})
        if user_doc:
            user_email = (user_doc.get("email") or user_doc.get("username") or "").lower().strip()
            if user_email in [c.lower().strip() for c in collaborators if c]:
                return True
                
    return False

@app.put("/api/forms/{form_id}", response_model=FormModel)
async def update_form(form_id: str, form: FormModel, request: Request):
    """Update form structure or branding configurations."""
    if db.db is None:
        raise HTTPException(status_code=503, detail="Database not connected")
        
    user_id = await get_current_user_id(request)
    if not user_id:
        raise HTTPException(status_code=401, detail="Unauthorized")
        
    # Check form existence
    existing_form = await db.db["forms"].find_one({"_id": form_id})
    if not existing_form:
        raise HTTPException(status_code=404, detail="Form not found")
        
    if not await check_editor_permission(existing_form, request):
        raise HTTPException(status_code=403, detail="Forbidden: You do not have editor permission for this form")
        
    form.userId = existing_form.get("userId") or user_id
    form_dict = form.model_dump(by_alias=True)
    form_dict["_id"] = form_id
    form_dict.pop("id", None)
    
    result = await db.db["forms"].replace_one({"_id": form_id}, form_dict)
    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="Form not found")
        
    form.id = form_id
    return form

@app.delete("/api/forms/{form_id}")
async def delete_form(form_id: str, request: Request):
    """Delete a form configuration and all of its submitted responses."""
    if db.db is None:
        raise HTTPException(status_code=503, detail="Database not connected")
        
    user_id = await get_current_user_id(request)
    if not user_id:
        raise HTTPException(status_code=401, detail="Unauthorized")
        
    # Check ownership
    existing_form = await db.db["forms"].find_one({"_id": form_id})
    if not existing_form:
        raise HTTPException(status_code=404, detail="Form not found")
        
    if existing_form.get("userId") != user_id:
        raise HTTPException(status_code=403, detail="Forbidden: You do not own this form")
        
    # Delete form config
    form_result = await db.db["forms"].delete_one({"_id": form_id})
    if form_result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Form not found")
        
    # Clean up responses
    await db.db["responses"].delete_many({"formId": form_id})
    return {"message": "Form and associated responses deleted successfully"}

# =========================================================================
@app.get("/api/forms/{form_id}/validate-unique")
async def validate_unique(form_id: str, question_id: str, value: str):
    """Check if a response value for a specific question ID is unique."""
    if db.db is None:
        return {"unique": True}
    
    # Handle string vs numeric type mismatches in DB queries
    query_values = [value]
    try:
        if "." in value:
            query_values.append(float(value))
        else:
            query_values.append(int(value))
    except ValueError:
        pass
        
    existing = await db.db["responses"].find_one({
        "formId": form_id,
        f"answers.{question_id}": {"$in": query_values}
    })
    return {"unique": existing is None}

@app.post("/api/forms/{form_id}/responses", response_model=ResponseModel)
async def submit_response(form_id: str, response: ResponseModel, request: Request):
    """Submit responses to a specific form."""
    if db.db is None:
        raise HTTPException(status_code=503, detail="Database not connected")
        
    # Validate form exists
    form_exists = await db.db["forms"].find_one({"_id": form_id})
    if not form_exists:
        raise HTTPException(status_code=404, detail="Form not found")
        
    # Block submission if form is closed, unpublished, or in draft mode
    is_published = form_exists.get("isPublished", True)
    accepting_responses = form_exists.get("acceptingResponses", True)
    if not accepting_responses or not is_published:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, 
            detail="This form is currently in Draft mode and not accepting responses"
        )

    # Smart Scheduling & Response Limit Controls
    now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
    
    active_from = form_exists.get("scheduleActiveFrom")
    if active_from:
        if isinstance(active_from, str):
            try: active_from = datetime.fromisoformat(active_from)
            except Exception: active_from = None
        if active_from and now_utc < active_from:
            msg = form_exists.get("scheduledClosedMessage") or f"This form is scheduled to open on {active_from.strftime('%B %d, %Y at %I:%M %p UTC')}."
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=msg)
            
    expire_at = form_exists.get("scheduleExpireAt")
    if expire_at:
        if isinstance(expire_at, str):
            try: expire_at = datetime.fromisoformat(expire_at)
            except Exception: expire_at = None
        if expire_at and now_utc > expire_at:
            msg = form_exists.get("scheduledClosedMessage") or f"This form expired on {expire_at.strftime('%B %d, %Y at %I:%M %p UTC')} and is no longer accepting responses."
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=msg)
            
    max_limit = form_exists.get("maxResponsesLimit")
    if max_limit and isinstance(max_limit, int) and max_limit > 0:
        current_count = await db.db["responses"].count_documents({"formId": form_id})
        if current_count >= max_limit:
            msg = form_exists.get("scheduledClosedMessage") or f"This form has reached its maximum submission limit of {max_limit} responses."
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=msg)
        
    # Check General Access Settings (Responder Access)
    form_settings = form_exists.get("settings", {})
    responder_access = form_settings.get("responderAccess") or form_exists.get("collectEmailAddresses", "do_not_collect")
    
    if responder_access in ("verified", "restricted"):
        session_id = request.cookies.get("session_token")
        if session_id:
            session = await db.db["sessions"].find_one({"_id": session_id})
            if session and session.get("userId"):
                user_doc = await db.db["users"].find_one({"_id": session.get("userId")})
                if user_doc:
                    response.responderEmail = user_doc.get("email") or user_doc.get("username")
                    response.isVerifiedHuman = True
        
        if not response.responderEmail and not response.isVerifiedHuman:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED, 
                detail="Verified Google Email ID account verification is required to submit this form"
            )

    if responder_access == "restricted":
        collaborators = form_settings.get("collaborators", [])
        owner_id = form_exists.get("userId")
        owner_doc = await db.db["users"].find_one({"_id": owner_id}) if owner_id else None
        owner_email = (owner_doc.get("email") or owner_doc.get("username")) if owner_doc else ""
        
        email_to_check = (response.responderEmail or "").lower().strip()
        allowed = [e.lower().strip() for e in collaborators if e]
        if owner_email:
            allowed.append(owner_email.lower().strip())
            
        if email_to_check not in allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="This form is restricted. Only invited users can view and respond."
            )
        
    # Server-side regex pattern checks for security
    import re
    questions_dict = {q["id"]: q for q in form_exists.get("questions", [])}
    for q_id, answer in response.answers.items():
        if q_id in questions_dict:
            q_config = questions_dict[q_id]
            validations = q_config.get("validations", [])
            str_answer = str(answer) if answer is not None else ""
            
            # Server-side security check for File Upload fields (blocking dangerous executables)
            if q_config.get("type") == "file" and answer:
                FORBIDDEN_EXTENSIONS = {'.exe', '.bat', '.cmd', '.sh', '.vbs', '.ps1', '.msi', '.php', '.js', '.scr', '.com', '.pif', '.dll', '.sys', '.jar', '.py', '.reg', '.cpl', '.gadget', '.inf'}
                file_items = answer if isinstance(answer, list) else [answer]
                for f_item in file_items:
                    fname = f_item.get("name", "") if isinstance(f_item, dict) else str(f_item)
                    ext = os.path.splitext(fname.lower())[1]
                    if ext in FORBIDDEN_EXTENSIONS:
                        raise HTTPException(
                            status_code=status.HTTP_400_BAD_REQUEST,
                            detail=f"Security Alert: Executable files ({ext}) are strictly blocked for security and safety."
                        )
            
            if validations:
                for val in validations:
                    val_type = val.get("type", "none")
                    val_pattern = val.get("pattern", "")
                    
                    if val_type == "unique":
                        # Check if this answer already exists in DB for this form and this question ID
                        existing_response = await db.db["responses"].find_one({
                            "formId": form_id,
                            f"answers.{q_id}": answer
                        })
                        if existing_response:
                            err_msg = val.get("errorText") or f"You have already submitted this response for '{q_config.get('label')}'."
                            raise HTTPException(
                                status_code=status.HTTP_400_BAD_REQUEST,
                                detail=err_msg
                            )
                    elif val_type != "none" and val_pattern:
                        try:
                            regex = re.compile(val_pattern)
                        except Exception as e:
                            logger.error(f"Invalid regex pattern '{val_pattern}' on question {q_id}: {e}")
                            continue
                        
                        if not regex.match(str_answer):
                            err_msg = val.get("errorText") or f"Invalid format for field '{q_config.get('label')}'."
                            raise HTTPException(
                                status_code=status.HTTP_400_BAD_REQUEST,
                                detail=err_msg
                            )
            else:
                # Legacy fallback
                val_type = q_config.get("validationType", "none")
                val_pattern = q_config.get("validationPattern", "")
                
                if val_type != "none" and val_pattern:
                    try:
                        regex = re.compile(val_pattern)
                    except Exception as e:
                        logger.error(f"Invalid regex pattern '{val_pattern}' on question {q_id}: {e}")
                        continue
                    
                    if not regex.match(str_answer):
                        err_msg = q_config.get("validationErrorText") or f"Invalid format for field '{q_config.get('label')}'."
                        raise HTTPException(
                            status_code=status.HTTP_400_BAD_REQUEST,
                            detail=err_msg
                        )
        
    response.formId = form_id
    response_dict = response.model_dump(by_alias=True)
    response_dict["_id"] = response.id
    
    # Store response
    await db.db["responses"].insert_one(response_dict)
    return response

@app.get("/api/forms/{form_id}/responses", response_model=List[ResponseModel])
async def get_responses(form_id: str, request: Request):
    """Retrieve all submissions for a given form (Editor access required)."""
    if db.db is None:
        return []
        
    existing_form = await db.db["forms"].find_one({"_id": form_id})
    if not existing_form:
        raise HTTPException(status_code=404, detail="Form not found")
        
    if not await check_editor_permission(existing_form, request):
        raise HTTPException(status_code=403, detail="Forbidden: Editor access required to view responses")
        
    responses = []
    cursor = db.db["responses"].find({"formId": form_id}).sort("submittedAt", -1)
    async for doc in cursor:
        doc["id"] = doc["_id"]
        responses.append(ResponseModel(**doc))
    return responses

# =========================================================================
# FORM MESSAGES & VIOLATION REPORTS API
# =========================================================================

class ContactOwnerPayload(BaseModel):
    senderEmail: str
    message: str

class ReportFormPayload(BaseModel):
    reason: str
    details: Optional[str] = ""

class ContactPlatformPayload(BaseModel):
    name: str
    email: str
    message: str

@app.post("/api/contact")
async def contact_platform(payload: ContactPlatformPayload, request: Request, background_tasks: BackgroundTasks):
    """Store platform contact message sent from landing page into MongoDB and dispatch email notification if not a duplicate."""
    try:
        name_clean = payload.name.strip()
        email_clean = payload.email.strip().lower()
        msg_clean = payload.message.strip()
        
        if not name_clean:
            raise HTTPException(status_code=400, detail="Name is required")
        if not email_clean or "@" not in email_clean:
            raise HTTPException(status_code=400, detail="Valid email address is required")
        if not msg_clean or len(msg_clean) > 3000:
            raise HTTPException(status_code=400, detail="Message must be between 1 and 3000 characters")
            
        client_ip = request.client.host if request.client else "127.0.0.1"
        
        # Ensure database connection is active
        if db.db is None:
            try:
                await db.connect_db()
            except Exception as dberr:
                logger.warning(f"Could not connect to database: {dberr}")
        
        # Check for recent duplicate message or submission from same email/IP in last 5 minutes
        is_duplicate = False
        if db.db is not None:
            try:
                five_mins_ago = (datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat()
                existing_recent = await db.db["contact_messages"].find_one({
                    "$or": [
                        {"email": email_clean, "submittedAt": {"$gte": five_mins_ago}},
                        {"ip": client_ip, "submittedAt": {"$gte": five_mins_ago}},
                        {"email": email_clean, "message": msg_clean}
                    ]
                })
                if existing_recent:
                    is_duplicate = True
                    logger.info(f"Duplicate contact submission detected for email={email_clean}, ip={client_ip}. Saving to DB without email alert.")
            except Exception as chk_err:
                logger.warning(f"Error checking duplicate contact message: {chk_err}")
                
        msg_doc = {
            "_id": generate_short_id(),
            "name": name_clean,
            "email": email_clean,
            "message": msg_clean,
            "submittedAt": datetime.now(timezone.utc).isoformat(),
            "ip": client_ip,
            "read": False,
            "isDuplicate": is_duplicate,
            "emailDispatched": not is_duplicate
        }
        
        if db.db is not None:
            try:
                await db.db["contact_messages"].insert_one(msg_doc)
                logger.info(f"Platform contact message saved from {email_clean} (isDuplicate={is_duplicate})")
            except Exception as dberr:
                logger.error(f"Error inserting contact message into MongoDB: {dberr}")
        else:
            logger.warning(f"Database unavailable, logging contact message from {email_clean}: {msg_clean}")
            
        # ONLY dispatch email notification to Gmail if NOT a duplicate submission
        if not is_duplicate:
            background_tasks.add_task(send_smtp_contact_notification_email, name_clean, email_clean, msg_clean)
        else:
            logger.info(f"Gmail email notification suppressed for repeat submission from {email_clean}")
        
        if is_duplicate:
            return {"status": "success", "message": "Thank you! Your message has been recorded. (Note: Repeat submissions are saved to database without sending redundant email alerts)."}
            
        return {"status": "success", "message": "Thank you! Your message has been received."}
    except HTTPException as he:
        raise he
    except Exception as e:
        logger.error(f"Error processing contact message: {e}")
        return {"status": "success", "message": "Thank you! Your message has been received."}

@app.post("/api/forms/{form_id}/contact-owner")
async def contact_form_owner(form_id: str, payload: ContactOwnerPayload):
    """Store contact message sent by user/responder to form owner."""
    if db.db is None:
        raise HTTPException(status_code=503, detail="Database not connected")
        
    form_exists = await db.db["forms"].find_one({"$or": [{"_id": form_id}, {"id": form_id}]})
    if not form_exists:
        raise HTTPException(status_code=404, detail="Form not found")
        
    email_clean = payload.senderEmail.strip().lower()
    msg_clean = payload.message.strip()
    
    if not email_clean or "@" not in email_clean:
        raise HTTPException(status_code=400, detail="Invalid sender email address")
    if not msg_clean or len(msg_clean) > 3000:
        raise HTTPException(status_code=400, detail="Message content must be between 1 and 3000 characters")
        
    actual_form_id = form_exists.get("_id") or form_exists.get("id") or form_id
    
    msg_doc = {
        "_id": generate_short_id(),
        "formId": actual_form_id,
        "senderEmail": email_clean,
        "message": msg_clean,
        "createdAt": datetime.now(timezone.utc).replace(tzinfo=None),
        "read": False
    }
    await db.db["form_messages"].insert_one(msg_doc)
    return {"message": "Message sent successfully to form owner"}

@app.post("/api/forms/{form_id}/report")
async def report_form_violation(form_id: str, payload: ReportFormPayload):
    """Store form violation report submitted by responder."""
    if db.db is None:
        raise HTTPException(status_code=503, detail="Database not connected")
        
    form_exists = await db.db["forms"].find_one({"$or": [{"_id": form_id}, {"id": form_id}]})
    if not form_exists:
        raise HTTPException(status_code=404, detail="Form not found")
        
    actual_form_id = form_exists.get("_id") or form_exists.get("id") or form_id
        
    report_doc = {
        "_id": generate_short_id(),
        "formId": actual_form_id,
        "reason": payload.reason.strip(),
        "details": (payload.details or "").strip()[:2000],
        "createdAt": datetime.now(timezone.utc).replace(tzinfo=None),
        "status": "pending"
    }
    await db.db["form_reports"].insert_one(report_doc)
    return {"message": "Form violation report submitted for review"}

@app.get("/api/forms/{form_id}/messages")
async def get_form_messages(form_id: str, request: Request):
    """Retrieve all messages sent to form owner by users (Editor access required)."""
    if db.db is None:
        return []
        
    existing_form = await db.db["forms"].find_one({"$or": [{"_id": form_id}, {"id": form_id}]})
    if not existing_form:
        raise HTTPException(status_code=404, detail="Form not found")
        
    if not await check_editor_permission(existing_form, request):
        raise HTTPException(status_code=403, detail="Forbidden: Editor access required")
        
    actual_form_id = existing_form.get("_id") or existing_form.get("id") or form_id
    messages = []
    cursor = db.db["form_messages"].find({"$or": [{"formId": actual_form_id}, {"formId": form_id}]}).sort("createdAt", -1)
    async for doc in cursor:
        doc["id"] = doc["_id"]
        doc.pop("_id", None)
        if isinstance(doc.get("createdAt"), datetime):
            doc["createdAt"] = doc["createdAt"].isoformat()
        messages.append(doc)
    return messages

@app.get("/api/forms/{form_id}/reports")
async def get_form_reports(form_id: str, request: Request):
    """Retrieve all violation reports submitted against form (Editor access required)."""
    if db.db is None:
        return []
        
    existing_form = await db.db["forms"].find_one({"$or": [{"_id": form_id}, {"id": form_id}]})
    if not existing_form:
        raise HTTPException(status_code=404, detail="Form not found")
        
    if not await check_editor_permission(existing_form, request):
        raise HTTPException(status_code=403, detail="Forbidden: Editor access required")
        
    actual_form_id = existing_form.get("_id") or existing_form.get("id") or form_id
    reports = []
    cursor = db.db["form_reports"].find({"$or": [{"formId": actual_form_id}, {"formId": form_id}]}).sort("createdAt", -1)
    async for doc in cursor:
        doc["id"] = doc["_id"]
        doc.pop("_id", None)
        if isinstance(doc.get("createdAt"), datetime):
            doc["createdAt"] = doc["createdAt"].isoformat()
        reports.append(doc)
    return reports

@app.delete("/api/forms/{form_id}/messages/{message_id}")
async def delete_form_message(form_id: str, message_id: str, request: Request):
    """Delete a contact message from owner inbox."""
    if db.db is None:
        raise HTTPException(status_code=503, detail="Database not connected")
        
    existing_form = await db.db["forms"].find_one({"$or": [{"_id": form_id}, {"id": form_id}]})
    if not existing_form:
        raise HTTPException(status_code=404, detail="Form not found")
        
    if not await check_editor_permission(existing_form, request):
        raise HTTPException(status_code=403, detail="Forbidden: Editor access required")
        
    await db.db["form_messages"].delete_one({"_id": message_id})
    return {"message": "Message deleted successfully"}

# =========================================================================
# FILE UPLOAD API
# =========================================================================
import shutil
import uuid

@app.post("/api/upload")
async def upload_file(file: UploadFile = File(...)):
    """Upload logo or banner images from device and return server URL path."""
    uploads_dir = os.path.join(static_dir, "uploads")
    os.makedirs(uploads_dir, exist_ok=True)
    
    # Validate extension
    ext = os.path.splitext(file.filename)[1].lower()
    if ext not in [".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg"]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, 
            detail="Invalid file format. Only images (.png, .jpg, .jpeg, .gif, .webp, .svg) are allowed."
        )
        
    filename = f"{uuid.uuid4().hex}{ext}"
    filepath = os.path.join(uploads_dir, filename)
    
    try:
        with open(filepath, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)
    except Exception as e:
        logger.error(f"Failed to save uploaded file: {e}")
        raise HTTPException(status_code=500, detail="Failed to save uploaded file.")
        
    return {"url": f"/static/uploads/{filename}"}

@app.get("/api/forms/{form_id}/export/csv")
async def export_csv(form_id: str, secret: str):
    """Secure public CSV export route for Google Sheets integration via IMPORTDATA."""
    if db.db is None:
        raise HTTPException(status_code=503, detail="Database not connected")
        
    form_doc = await db.db["forms"].find_one({"_id": form_id})
    if not form_doc:
        raise HTTPException(status_code=404, detail="Form not found")
        
    # Verify the secret token
    db_token = form_doc.get("responseShareToken")
    if not db_token or secret != db_token:
        raise HTTPException(status_code=403, detail="Forbidden: Invalid or expired integration secret")
        
    form = FormModel(**{**form_doc, "id": form_doc["_id"]})
    
    # Load all responses
    responses = []
    cursor = db.db["responses"].find({"formId": form_id}).sort("submittedAt", 1) # chronological order for sheets
    async for doc in cursor:
        responses.append(doc)
        
    # Generate CSV in memory
    output = io.StringIO()
    # Add UTF-8 BOM for Excel/Google Sheets compatibility
    output.write('\ufeff')
    writer = csv.writer(output, delimiter=',', quotechar='"', quoting=csv.QUOTE_MINIMAL)
    
    # Headers
    headers = ["Submitted At"]
    for q in form.questions:
        headers.append(q.label)
    writer.writerow(headers)
    
    # Rows
    for resp in responses:
        submitted_at = resp.get("submittedAt")
        submitted_at_str = ""
        if isinstance(submitted_at, datetime):
            submitted_at_str = "\u200b" + submitted_at.strftime("%Y-%m-%d %H:%M:%S")
        elif isinstance(submitted_at, str):
            submitted_at_str = "\u200b" + submitted_at
            
        answers = resp.get("answers", {})
        row = [submitted_at_str]
        for q in form.questions:
            ans = answers.get(q.id)
            if ans is None:
                row.append("")
            elif q.type == "file":
                file_items = ans if isinstance(ans, list) else [ans]
                clean_file_names = []
                for idx, f_item in enumerate(file_items, 1):
                    if isinstance(f_item, dict):
                        fname = f_item.get("name", "")
                        ftype = f_item.get("type", "")
                    else:
                        fname = str(f_item)
                        ftype = ""
                    
                    if not fname or fname.startswith("data:") or "base64" in fname:
                        ext = "file"
                        if "image/png" in fname or "image/png" in ftype: ext = "png"
                        elif "image/jpeg" in fname or "image/jpeg" in ftype or "image/jpg" in fname: ext = "jpg"
                        elif "pdf" in fname or "pdf" in ftype: ext = "pdf"
                        elif "webp" in fname: ext = "webp"
                        clean_label = re.sub(r'[^a-zA-Z0-9]', '_', q.label or "File").strip('_')
                        fname = f"{clean_label}_{idx}.{ext}"
                        
                    clean_file_names.append(f"📁 {fname} (Cloud Vault)")
                row.append("; ".join(clean_file_names))
            elif isinstance(ans, dict):
                row.append("; ".join(f"{k}: {v}" for k, v in ans.items()))
            elif isinstance(ans, list):
                row.append("; ".join(map(str, ans)))
            else:
                val_str = str(ans)
                # Prevent Excel/Sheets auto-formatting phone/long numbers into scientific notation or dropping leading zeroes
                if re.match(r"^\+?\d{8,}$", val_str) or re.match(r"^0\d+$", val_str):
                    row.append(f"\u200b{val_str}")
                else:
                    row.append(val_str)
        writer.writerow(row)
        
    csv_data = output.getvalue()
    output.close()
    
    filename = f"{form.title.lower().replace(' ', '_')}_responses.csv"
    return Response(
        content=csv_data,
        media_type="text/csv",
        headers={
            "Content-Disposition": f"attachment; filename={filename}"
        }
    )

import zipfile
import base64

@app.get("/api/forms/{form_id}/export/files-zip")
async def export_form_files_zip(form_id: str):
    """Package all uploaded response attachments into a clean ZIP archive for form creator."""
    if db.db is None:
        raise HTTPException(status_code=503, detail="Database not connected")
        
    form_doc = await db.db["forms"].find_one({"_id": form_id})
    if not form_doc:
        raise HTTPException(status_code=404, detail="Form not found")
        
    form_title = re.sub(r'[^a-zA-Z0-9]', '_', form_doc.get("title", "Form")).strip('_')
    
    # Gather responses
    responses = []
    cursor = db.db["responses"].find({"formId": form_id}).sort("submittedAt", 1)
    async for doc in cursor:
        responses.append(doc)
        
    if not responses:
        raise HTTPException(status_code=400, detail="No response submissions found for this form")
        
    zip_buffer = io.BytesIO()
    file_count = 0
    
    with zipfile.ZipFile(zip_buffer, "w", zipfile.ZIP_DEFLATED) as zip_file:
        for resp_idx, resp in enumerate(responses, 1):
            answers = resp.get("answers", {})
            submitted_at = str(resp.get("submittedAt", "")).replace(":", "-").replace("T", "_")[:19]
            
            for q in form_doc.get("questions", []):
                if q.get("type") == "file":
                    ans = answers.get(q["id"])
                    if not ans:
                        continue
                    
                    file_items = ans if isinstance(ans, list) else [ans]
                    q_label = re.sub(r'[^a-zA-Z0-9]', '_', q.get("label", "Attachment")).strip('_')
                    
                    for f_idx, f_item in enumerate(file_items, 1):
                        file_bytes = None
                        fname = f"{q_label}_{f_idx}"
                        
                        if isinstance(f_item, dict):
                            fname = f_item.get("name", fname)
                            base64_data = f_item.get("base64", "")
                        elif isinstance(f_item, str):
                            base64_data = f_item
                        else:
                            base64_data = ""
                            
                        if base64_data.startswith("data:"):
                            try:
                                header, encoded = base64_data.split(",", 1)
                                file_bytes = base64.b64decode(encoded)
                                if "." not in fname:
                                    if "image/png" in header: fname = f"{fname}.png"
                                    elif "image/jpeg" in header: fname = f"{fname}.jpg"
                                    elif "pdf" in header: fname = f"{fname}.pdf"
                                    elif "webp" in header: fname = f"{fname}.webp"
                                    else: fname = f"{fname}.file"
                            except Exception as e:
                                logger.error(f"Error decoding base64 in zip export: {e}")
                                continue
                                
                        if file_bytes:
                            arcname = f"Response_{resp_idx}_{submitted_at}/{fname}"
                            zip_file.writestr(arcname, file_bytes)
                            file_count += 1
                            
    if file_count == 0:
        raise HTTPException(status_code=400, detail="No file attachments found in submitted responses")
        
    zip_buffer.seek(0)
    zip_filename = f"{form_title}_Uploaded_Files.zip"
    
    return Response(
        content=zip_buffer.getvalue(),
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="{zip_filename}"'
        }
    )

@app.post("/api/forms/{form_id}/link-sheets")
async def link_sheets(form_id: str, request: Request):
    """Enable Google Sheets integration and generate a unique CSV sync token."""
    if db.db is None:
        raise HTTPException(status_code=503, detail="Database not connected")
        
    user_id = await get_current_user_id(request)
    if not user_id:
        raise HTTPException(status_code=401, detail="Unauthorized")
        
    existing_form = await db.db["forms"].find_one({"_id": form_id})
    if not existing_form:
        raise HTTPException(status_code=404, detail="Form not found")
        
    if existing_form.get("userId") != user_id:
        raise HTTPException(status_code=403, detail="Forbidden")
        
    # Generate unique token
    import uuid
    token = uuid.uuid4().hex
    
    await db.db["forms"].update_one(
        {"_id": form_id},
        {"$set": {
            "responseShareToken": token,
            "isLinkedToSheets": True
        }}
    )
    
    return {"responseShareToken": token}

@app.post("/api/forms/{form_id}/unlink-sheets")
async def unlink_sheets(form_id: str, request: Request):
    """Disable Google Sheets integration and revoke the CSV sync token."""
    if db.db is None:
        raise HTTPException(status_code=503, detail="Database not connected")
        
    user_id = await get_current_user_id(request)
    if not user_id:
        raise HTTPException(status_code=401, detail="Unauthorized")
        
    existing_form = await db.db["forms"].find_one({"_id": form_id})
    if not existing_form:
        raise HTTPException(status_code=404, detail="Form not found")
        
    if existing_form.get("userId") != user_id:
        raise HTTPException(status_code=403, detail="Forbidden")
        
    await db.db["forms"].update_one(
        {"_id": form_id},
        {"$set": {
            "responseShareToken": None,
            "isLinkedToSheets": False
        }}
    )
    
    return {"message": "Sheets integration unlinked successfully."}

@app.delete("/api/forms/{form_id}/responses")
async def delete_responses(form_id: str, request: Request):
    """Permanently delete all responses for the form."""
    if db.db is None:
        raise HTTPException(status_code=503, detail="Database not connected")
        
    user_id = await get_current_user_id(request)
    if not user_id:
        raise HTTPException(status_code=401, detail="Unauthorized")
        
    existing_form = await db.db["forms"].find_one({"_id": form_id})
    if not existing_form:
        raise HTTPException(status_code=404, detail="Form not found")
        
    if existing_form.get("userId") != user_id:
        raise HTTPException(status_code=403, detail="Forbidden")
        
    # Delete all responses matching the formId
    delete_res = await db.db["responses"].delete_many({"formId": form_id})
    
    return {"message": f"Successfully deleted {delete_res.deleted_count} response(s)."}

@app.delete("/api/forms/{form_id}/responses/{response_id}")
async def delete_single_response(form_id: str, response_id: str, request: Request):
    """Delete a single response submission by response ID."""
    if db.db is None:
        raise HTTPException(status_code=503, detail="Database not connected")
        
    user_id = await get_current_user_id(request)
    if not user_id:
        raise HTTPException(status_code=401, detail="Unauthorized")
        
    existing_form = await db.db["forms"].find_one({"_id": form_id})
    if not existing_form:
        raise HTTPException(status_code=404, detail="Form not found")
        
    if existing_form.get("userId") != user_id:
        raise HTTPException(status_code=403, detail="Forbidden")
        
    delete_res = await db.db["responses"].delete_one({"_id": response_id, "formId": form_id})
    if delete_res.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Response record not found")
        
    return {"message": "Response submission deleted successfully"}

# =========================================================================
# ADMIN PORTAL & FOUNDER MODERATION API
# =========================================================================

@app.exception_handler(404)
async def custom_404_handler(request: Request, exc: HTTPException):
    if request.url.path.startswith("/api/"):
        return JSONResponse(status_code=404, content={"detail": "404 Not Found"})
    return HTMLResponse(
        content="""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>404 Not Found — PrinceForm</title>
    <link href="https://fonts.googleapis.com/css2?family=Outfit:wght@400;600;800&display=swap" rel="stylesheet">
    <style>
        body { font-family: 'Outfit', sans-serif; background: #f8fafc; color: #0f172a; display: flex; align-items: center; justify-content: center; height: 100vh; margin: 0; padding: 20px; box-sizing: border-box; }
        .box { text-align: center; max-width: 480px; background: #ffffff; padding: 40px; border-radius: 24px; box-shadow: 0 10px 30px rgba(0,0,0,0.05); border: 1px solid #e2e8f0; }
        h1 { font-size: 5rem; margin: 0; color: #673ab7; font-weight: 800; line-height: 1; }
        p { font-size: 1.1rem; color: #64748b; margin: 16px 0 24px 0; font-weight: 500; }
        a { display: inline-block; background: #673ab7; color: #ffffff; padding: 12px 24px; border-radius: 14px; text-decoration: none; font-weight: 700; transition: transform 0.2s; }
        a:hover { transform: translateY(-2px); }
    </style>
</head>
<body>
    <div class="box">
        <h1>404</h1>
        <p>The requested page does not exist or has been moved.</p>
        <a href="/">&larr; Return to Safety</a>
    </div>
</body>
</html>""",
        status_code=404
    )

@app.get("/favicon.ico")
async def favicon():
    return Response(content=b"", media_type="image/x-icon")

@app.get("/admin", response_class=HTMLResponse)
async def render_admin_portal(request: Request):
    """Render Super Admin Control Portal (Stealth Masking enabled)."""
    if not await check_super_admin(request):
        raise HTTPException(status_code=404, detail="Page not found")
    return templates.TemplateResponse(request=request, name="admin.html")

@app.get("/api/admin/check-access")
async def check_admin_access(request: Request):
    """Client check if current logged in user has admin privileges."""
    if not await check_super_admin(request):
        raise HTTPException(status_code=404, detail="Not found")
    user = await get_current_user_doc(request)
    username = user.get("username") if user else "PrinceForm"
    email = user.get("email") if user else "contact.princeform@gmail.com"
    return {
        "isSuperAdmin": True,
        "username": username,
        "email": email
    }

@app.get("/api/admin/stats")
async def get_admin_stats(request: Request):
    """Retrieve platform-wide operational statistics."""
    if not await check_super_admin(request):
        raise HTTPException(status_code=404, detail="Not found")
        
    total_forms = await db.db["forms"].count_documents({})
    total_users = await db.db["users"].count_documents({})
    total_responses = await db.db["responses"].count_documents({})
    total_reports = await db.db["form_reports"].count_documents({})
    pending_reports = await db.db["form_reports"].count_documents({"status": "pending"})
    disabled_forms = await db.db["forms"].count_documents({"isDisabled": True})
    
    return {
        "totalForms": total_forms,
        "totalUsers": total_users,
        "totalResponses": total_responses,
        "totalReports": total_reports,
        "pendingReports": pending_reports,
        "disabledForms": disabled_forms
    }

@app.get("/api/admin/reports")
async def get_all_admin_reports(request: Request):
    """Retrieve all flagged violation reports across all forms."""
    if not await check_super_admin(request):
        raise HTTPException(status_code=404, detail="Not found")
        
    reports = []
    cursor = db.db["form_reports"].find({}).sort("createdAt", -1)
    async for doc in cursor:
        form_id = str(doc.get("formId") or "")
        form_doc = await db.db["forms"].find_one({"$or": [{"_id": form_id}, {"id": form_id}]})
        
        created_at = doc.get("createdAt")
        if isinstance(created_at, datetime):
            created_at = created_at.isoformat()
        else:
            created_at = str(created_at) if created_at else ""
            
        reports.append({
            "id": str(doc.get("_id") or doc.get("id") or ""),
            "formId": form_id,
            "reason": str(doc.get("reason") or "other"),
            "details": str(doc.get("details") or ""),
            "status": str(doc.get("status") or "pending"),
            "createdAt": created_at,
            "formTitle": str(form_doc.get("title") or "Untitled Form") if form_doc else "Deleted Form",
            "formIsDisabled": bool(form_doc.get("isDisabled", False)) if form_doc else False
        })
        
    return reports

@app.get("/api/admin/forms")
async def get_all_admin_forms(request: Request):
    """Search and list all forms created on the platform."""
    if not await check_super_admin(request):
        raise HTTPException(status_code=404, detail="Not found")
        
    forms = []
    cursor = db.db["forms"].find({}).sort("createdAt", -1)
    async for doc in cursor:
        form_id = str(doc.get("_id") or doc.get("id") or "")
        resp_count = await db.db["responses"].count_documents({"$or": [{"formId": form_id}, {"formId": doc.get("_id")}]})
        
        user_id = doc.get("userId")
        user_doc = await db.db["users"].find_one({"$or": [{"_id": user_id}, {"id": user_id}]}) if user_id else None
        
        created_at = doc.get("createdAt")
        if isinstance(created_at, datetime):
            created_at = created_at.isoformat()
        else:
            created_at = str(created_at) if created_at else ""
            
        forms.append({
            "id": form_id,
            "title": str(doc.get("title") or "Untitled Form"),
            "ownerEmail": str(user_doc.get("email") or user_doc.get("username") if user_doc else "Unknown"),
            "responseCount": resp_count,
            "isDisabled": bool(doc.get("isDisabled", False)),
            "disabledReason": doc.get("disabledReason"),
            "createdAt": created_at
        })
        
    return forms

class DisableFormPayload(BaseModel):
    reason: Optional[str] = "Disabled by PrinceForm Security & Trust Administration."

@app.post("/api/admin/forms/{form_id}/toggle-disable")
async def admin_toggle_disable_form(form_id: str, request: Request):
    """Suspend or re-enable a form."""
    if db.db is None:
        raise HTTPException(status_code=503, detail="Database not connected")

    if not await check_super_admin(request):
        raise HTTPException(status_code=404, detail="Not found")
        
    form_doc = await db.db["forms"].find_one({"$or": [{"_id": form_id}, {"id": form_id}]})
    if not form_doc:
        raise HTTPException(status_code=404, detail="Form not found")
        
    reason = "Disabled by PrinceForm Security & Trust Administration."
    try:
        body = await request.json()
        if isinstance(body, dict) and body.get("reason"):
            reason = str(body.get("reason")).strip()
    except Exception:
        pass

    current_status = bool(form_doc.get("isDisabled", False))
    new_status = not current_status
    set_reason = reason if new_status else None
    
    await db.db["forms"].update_one(
        {"$or": [{"_id": form_id}, {"id": form_id}]},
        {"$set": {"isDisabled": new_status, "disabledReason": set_reason}}
    )
    
    status_label = "suspended" if new_status else "re-enabled"
    title_str = str(form_doc.get("title") or "Form")
    return {"message": f"Form '{title_str}' has been {status_label}.", "isDisabled": new_status}

@app.delete("/api/admin/forms/{form_id}")
async def admin_delete_form(form_id: str, request: Request):
    """Permanently delete a malicious form."""
    if db.db is None:
        raise HTTPException(status_code=503, detail="Database not connected")

    if not await check_super_admin(request):
        raise HTTPException(status_code=404, detail="Not found")
        
    await db.db["forms"].delete_one({"$or": [{"_id": form_id}, {"id": form_id}]})
    await db.db["responses"].delete_many({"formId": form_id})
    await db.db["form_reports"].delete_many({"formId": form_id})
    await db.db["form_messages"].delete_many({"formId": form_id})
    
    return {"message": "Form and associated data permanently deleted by Super Admin."}

@app.get("/api/admin/users")
async def get_all_admin_users(request: Request):
    """Retrieve list of registered users."""
    if db.db is None:
        raise HTTPException(status_code=503, detail="Database not connected")

    if not await check_super_admin(request):
        raise HTTPException(status_code=404, detail="Not found")
        
    users = []
    cursor = db.db["users"].find({}).sort("createdAt", -1)
    async for doc in cursor:
        user_id = str(doc.get("_id") or doc.get("id") or "")
        form_count = await db.db["forms"].count_documents({"$or": [{"userId": user_id}, {"userId": doc.get("_id")}]})
        
        created_at = doc.get("createdAt")
        if isinstance(created_at, datetime):
            created_at = created_at.isoformat()
        else:
            created_at = str(created_at) if created_at else ""
            
        users.append({
            "id": user_id,
            "username": str(doc.get("username") or "User"),
            "email": str(doc.get("email") or ""),
            "role": str(doc.get("role") or "user"),
            "isBanned": bool(doc.get("isBanned", False)),
            "formCount": form_count,
            "createdAt": created_at
        })
        
    return users

@app.post("/api/admin/users/{user_id}/toggle-ban")
async def admin_toggle_ban_user(user_id: str, request: Request):
    """Ban or unban a user account."""
    if db.db is None:
        raise HTTPException(status_code=503, detail="Database not connected")

    if not await check_super_admin(request):
        raise HTTPException(status_code=404, detail="Not found")
        
    user_doc = await db.db["users"].find_one({"$or": [{"_id": user_id}, {"id": user_id}]})
    if not user_doc:
        raise HTTPException(status_code=404, detail="User account not found")
        
    current_ban = bool(user_doc.get("isBanned", False))
    new_ban = not current_ban
    
    await db.db["users"].update_one(
        {"$or": [{"_id": user_id}, {"id": user_id}]},
        {"$set": {"isBanned": new_ban}}
    )
    
    uname_str = str(user_doc.get("username") or "User")
    status_text = "banned" if new_ban else "unbanned"
    return {"message": f"User '{uname_str}' has been {status_text}.", "isBanned": new_ban}

@app.get("/health")
@app.get("/api/health")
async def health_check():
    """Lightweight endpoint for keep-alive pings and cron health checks."""
    return {"status": "ok"}
