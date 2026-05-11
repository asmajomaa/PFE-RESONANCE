import os
from supabase import create_client, Client

url = "https://kvcmheqcmoenwqfevgof.supabase.co"
key = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJzdXBhYmFzZSIsInJlZiI6Imt2Y21oZXFjbW9lbndxZmV2Z29mIiwicm9sZSI6ImFub24iLCJpYXQiOjE3Nzc3Mzc1MzQsImV4cCI6MjA5MzMxMzUzNH0.HQp9e6zrNt0wdUYzBtZJx0dj0ktfBvZNpHhtuP-QJnU"

supabase: Client = create_client(url, key)

def check_profiles():
    print(f"Checking profiles at {url}...")
    try:
        res = supabase.table("profiles").select("*").execute()
        if res.data:
            print(f"Found {len(res.data)} profiles:")
            for p in res.data:
                print(f"- {p.get('email')} ({p.get('role')}) - Name: {p.get('full_name')}")
        else:
            print("No profiles found.")
    except Exception as e:
        print(f"Failed to check profiles: {e}")

if __name__ == "__main__":
    check_profiles()
