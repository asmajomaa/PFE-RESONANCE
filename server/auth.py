import os
from typing import Optional
from pydantic import BaseModel
from supabase import create_client, Client
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

SUPABASE_URL = os.environ.get("SUPABASE_URL")
SUPABASE_ANON_KEY = os.environ.get("SUPABASE_ANON_KEY")

if not SUPABASE_URL or not SUPABASE_ANON_KEY:
    raise ValueError("SUPABASE_URL and SUPABASE_ANON_KEY must be set in the environment")

supabase: Client = create_client(SUPABASE_URL, SUPABASE_ANON_KEY)

class Token(BaseModel):
    access_token: str
    token_type: str

class TokenData(BaseModel):
    username: Optional[str] = None
    role: Optional[str] = None
    user_id: Optional[str] = None

class User(BaseModel):
    id: str
    username: str
    email: Optional[str] = None
    full_name: Optional[str] = None
    disabled: bool = False
    role: str # 'student' or 'teacher'

def get_user_from_token(token: str) -> Optional[User]:
    """
    Verify the Supabase JWT and return the user profile.
    """
    try:
        # Verify the token with Supabase
        res = supabase.auth.get_user(token)
        if not res.user:
            return None
        
        supabase_user = res.user
        
        # Fetch profile information from our 'profiles' table
        profile_res = supabase.table("profiles").select("*").eq("id", supabase_user.id).single().execute()
        
        if not profile_res.data:
            # Fallback or create profile if missing? For now, return a basic user
            return User(
                id=supabase_user.id,
                username=supabase_user.email,
                email=supabase_user.email,
                full_name=supabase_user.user_metadata.get("full_name"),
                role=supabase_user.user_metadata.get("role", "student")
            )
        
        profile = profile_res.data
        return User(
            id=profile["id"],
            username=profile["email"],
            email=profile["email"],
            full_name=profile.get("full_name"),
            role=profile.get("role", "student"),
            disabled=False
        )
    except Exception as e:
        print(f"Error validating Supabase token: {e}")
        return None
