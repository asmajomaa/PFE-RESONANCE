import os
from supabase import create_client, Client

url = "https://kvcmheqcmoenwqfevgof.supabase.co"
key = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJzdXBhYmFzZSIsInJlZiI6Imt2Y21oZXFjbW9lbndxZmV2Z29mIiwicm9sZSI6ImFub24iLCJpYXQiOjE3Nzc3Mzc1MzQsImV4cCI6MjA5MzMxMzUzNH0.HQp9e6zrNt0wdUYzBtZJx0dj0ktfBvZNpHhtuP-QJnU"

supabase: Client = create_client(url, key)

def test_login(email, password):
    print(f"\nTesting login for: {email} / {password}")
    try:
        res = supabase.auth.sign_in_with_password({
            "email": email,
            "password": password
        })
        if res.session:
            print(f"  [SUCCESS] Login successful for {email}")
            print(f"  User ID: {res.user.id}")
            print(f"  Role: {res.user.user_metadata.get('role')}")
        else:
            print(f"  [FAILURE] Login failed for {email} (No session)")
    except Exception as e:
        print(f"  [ERROR] Login failed for {email}: {e}")

if __name__ == "__main__":
    test_login("teacher@resonance.dev", "teacher123")
    test_login("student@resonance.dev", "student123")
