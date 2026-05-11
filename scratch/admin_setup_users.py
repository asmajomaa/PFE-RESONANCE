"""
Supabase Admin: Auto-confirm users and create test accounts
Uses the service_role key to bypass email confirmation requirement.
"""
import sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

import requests
import json
import os
from dotenv import load_dotenv

load_dotenv()

SUPABASE_URL = os.getenv("NEXT_PUBLIC_SUPABASE_URL")
SERVICE_ROLE_KEY = "sb_secret_iF1Ace1V0KASDlmzD7-ctQ_96rXviyJ"

ADMIN_HEADERS = {
    "apikey": SERVICE_ROLE_KEY,
    "Authorization": f"Bearer {SERVICE_ROLE_KEY}",
    "Content-Type": "application/json",
}

print(f"[CONFIG] URL: {SUPABASE_URL}")
print(f"[CONFIG] Service Key: {SERVICE_ROLE_KEY[:15]}...")

# ---- Step 1: List all existing users ----
print("\n[STEP 1] Listing all existing users...")
res = requests.get(f"{SUPABASE_URL}/auth/v1/admin/users", headers=ADMIN_HEADERS)
if res.status_code == 200:
    data = res.json()
    users = data.get("users", [])
    print(f"   Found {len(users)} user(s)")
    for u in users:
        confirmed = u.get("email_confirmed_at")
        print(f"   - {u.get('email')} | confirmed: {'YES' if confirmed else 'NO'} | id: {u.get('id','')[:8]}...")
        
        # Auto-confirm unconfirmed users
        if not confirmed:
            print(f"     -> Auto-confirming {u.get('email')}...")
            confirm_res = requests.put(
                f"{SUPABASE_URL}/auth/v1/admin/users/{u['id']}",
                headers=ADMIN_HEADERS,
                json={"email_confirm": True}
            )
            if confirm_res.status_code == 200:
                print(f"     -> CONFIRMED!")
            else:
                print(f"     -> Failed: {confirm_res.status_code} {confirm_res.text[:100]}")
else:
    print(f"   ERROR: {res.status_code} - {res.text[:200]}")
    if res.status_code == 401:
        print("   The service_role key may be incorrect or expired.")
    sys.exit(1)

# ---- Step 2: Create test student ----
print("\n[STEP 2] Creating test student account...")
student_res = requests.post(
    f"{SUPABASE_URL}/auth/v1/admin/users",
    headers=ADMIN_HEADERS,
    json={
        "email": "student@resonance.dev",
        "password": "student123",
        "email_confirm": True,
        "user_metadata": {"role": "student", "full_name": "Alex Rivera"}
    }
)
if student_res.status_code == 200:
    print("   [OK] Student created: student@resonance.dev / student123")
elif "already been registered" in student_res.text or "already exists" in student_res.text:
    print("   [OK] Student already exists: student@resonance.dev / student123")
    # Confirm them just in case
    existing = student_res.json()
    uid = existing.get("id") or existing.get("user", {}).get("id")
    if uid:
        requests.put(f"{SUPABASE_URL}/auth/v1/admin/users/{uid}", headers=ADMIN_HEADERS, json={"email_confirm": True})
else:
    print(f"   Error: {student_res.status_code} - {student_res.text[:200]}")

# ---- Step 3: Create test teacher ----
print("\n[STEP 3] Creating test teacher account...")
teacher_res = requests.post(
    f"{SUPABASE_URL}/auth/v1/admin/users",
    headers=ADMIN_HEADERS,
    json={
        "email": "teacher@resonance.dev",
        "password": "teacher123",
        "email_confirm": True,
        "user_metadata": {"role": "teacher", "full_name": "Dr. Resonance"}
    }
)
if teacher_res.status_code == 200:
    print("   [OK] Teacher created: teacher@resonance.dev / teacher123")
elif "already been registered" in teacher_res.text or "already exists" in teacher_res.text:
    print("   [OK] Teacher already exists: teacher@resonance.dev / teacher123")
    existing = teacher_res.json()
    uid = existing.get("id") or existing.get("user", {}).get("id")
    if uid:
        requests.put(f"{SUPABASE_URL}/auth/v1/admin/users/{uid}", headers=ADMIN_HEADERS, json={"email_confirm": True})
else:
    print(f"   Error: {teacher_res.status_code} - {teacher_res.text[:200]}")

# ---- Step 4: Verify login works ----
print("\n[STEP 4] Verifying login works...")
ANON_KEY = os.getenv("NEXT_PUBLIC_SUPABASE_ANON_KEY")
login_res = requests.post(
    f"{SUPABASE_URL}/auth/v1/token?grant_type=password",
    headers={"apikey": ANON_KEY, "Content-Type": "application/json"},
    json={"email": "student@resonance.dev", "password": "student123"}
)
if login_res.status_code == 200:
    token = login_res.json().get("access_token", "")
    print(f"   [PASS] Student login successful! Token: {token[:30]}...")
else:
    error = login_res.json().get("error_description", login_res.text[:100])
    print(f"   [FAIL] Login failed: {error}")

print("\n" + "="*60)
print("READY TO USE:")
print("  Student: student@resonance.dev / student123")
print("  Teacher: teacher@resonance.dev / teacher123")
print("="*60)
