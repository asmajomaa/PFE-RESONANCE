"""Verify Supabase persistence after schema deployment."""
from dotenv import load_dotenv
load_dotenv()
import os
from supabase import create_client

client = create_client(
    os.getenv("NEXT_PUBLIC_SUPABASE_URL"),
    os.getenv("NEXT_PUBLIC_SUPABASE_ANON_KEY")
)

print("=" * 60)
print("  SUPABASE PERSISTENCE VERIFICATION")
print("=" * 60)

# 1. Check student_mastery
print("\n[student_mastery]")
r = client.table("student_mastery").select("*").execute()
for row in r.data:
    sid = row["student_id"][:12]
    nid = row["node_id"]
    ms = row["mastery_score"]
    ic = row["interaction_count"]
    print(f"  Student: {sid}... | Node: {nid} | Mastery: {ms} | Interactions: {ic}")
print(f"  Total records: {len(r.data)}")

# 2. Check resonance_documents
print("\n[resonance_documents]")
r2 = client.table("resonance_documents").select("*").limit(5).execute()
print(f"  Total records: {len(r2.data)}")

# 3. Check profiles
print("\n[profiles]")
r3 = client.table("profiles").select("*").limit(5).execute()
print(f"  Total records: {len(r3.data)}")

print("\n" + "=" * 60)
print("  ALL TABLES ACCESSIBLE - PGRST205 RESOLVED")
print("=" * 60)
