import os
from supabase import create_client, Client

# Hardcoded for the script to avoid path issues
url = "https://kvcmheqcmoenwqfevgof.supabase.co"
key = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJzdXBhYmFzZSIsInJlZiI6Imt2Y21oZXFjbW9lbndxZmV2Z29mIiwicm9sZSI6ImFub24iLCJpYXQiOjE3Nzc3Mzc1MzQsImV4cCI6MjA5MzMxMzUzNH0.HQp9e6zrNt0wdUYzBtZJx0dj0ktfBvZNpHhtuP-QJnU"

supabase: Client = create_client(url, key)

def test_auth():
    print(f"Testing connection to {url}...")
    try:
        print("Successfully initialized Supabase client.")
        
        test_email = "debug_tester_123@resonance.edu"
        test_pass = "ResonanceDebug123!"
        
        print(f"Attempting to sign up {test_email}...")
        try:
            res = supabase.auth.sign_up({
                "email": test_email,
                "password": test_pass,
                "options": {
                    "data": {"role": "student", "full_name": "Debug Tester"}
                }
            })
            print("Signup response received.")
            if res.user:
                print(f"User created: {res.user.id}")
            else:
                print("No user in response.")
        except Exception as e:
            print(f"Signup failed: {e}")

        print(f"Attempting to sign in {test_email}...")
        try:
            res = supabase.auth.sign_in_with_password({
                "email": test_email,
                "password": test_pass
            })
            print("Signin response received.")
            if res.session:
                print("Session established successfully.")
                user_id = res.user.id
                print(f"User ID: {user_id}")
                
                # Check profiles table
                print("Checking profiles table...")
                profile_res = supabase.table("profiles").select("*").eq("id", user_id).execute()
                if profile_res.data:
                    print(f"Profile found: {profile_res.data}")
                else:
                    print("Profile NOT found. Trigger might be missing.")
            else:
                print("Signin failed (no session). Check if email confirmation is required.")
        except Exception as e:
            print(f"Signin failed: {e}")

    except Exception as e:
        print(f"General failure: {e}")

if __name__ == "__main__":
    test_auth()
