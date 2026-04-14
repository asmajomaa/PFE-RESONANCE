import { createClient } from '@supabase/supabase-js';
import dotenv from 'dotenv';
import path from 'path';

dotenv.config({ path: path.resolve(__dirname, '../../web/.env.local') });

const supabaseUrl = process.env.NEXT_PUBLIC_SUPABASE_URL;
const supabaseKey = process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY;
const supabaseServiceKey = process.env.SUPABASE_SERVICE_ROLE_KEY; // I might need this for admin creation

if (!supabaseUrl || !supabaseKey) {
  console.error('Missing Supabase variables');
  process.exit(1);
}

const supabase = createClient(supabaseUrl, supabaseServiceKey || supabaseKey);

async function seed() {
  console.log('Seeding users...');
  
  const testUsers = [
    { email: 'teacher@resonance.ai', password: 'password', role: 'teacher', full_name: 'Professor Resonance' },
    { email: 'student@resonance.ai', password: 'password', role: 'student', full_name: 'Steward Student' }
  ];

  for (const user of testUsers) {
    console.log(`Creating user: ${user.email}`);
    const { data: authData, error: authError } = await supabase.auth.admin.createUser({
      email: user.email,
      password: user.password,
      email_confirm: true,
      user_metadata: { role: user.role, full_name: user.full_name }
    });

    if (authError) {
      console.error(`Error creating auth user ${user.email}:`, authError.message);
      continue;
    }

    console.log(`Successfully created auth user ${user.email}`);
    
    // The trigger should automatically create the profile, but let's check
    const { data: profile, error: profileError } = await supabase
      .from('profiles')
      .select('*')
      .eq('id', authData.user.id)
      .single();

    if (profileError || !profile) {
      console.log(`Profile not found for ${user.email}, creating manually...`);
      const { error: insertError } = await supabase
        .from('profiles')
        .insert({
          id: authData.user.id,
          email: user.email,
          role: user.role,
          full_name: user.full_name
        });
      if (insertError) console.error(`Error inserting profile for ${user.email}:`, insertError.message);
    } else {
      console.log(`Profile verified for ${user.email}`);
    }
  }

  console.log('Seed complete!');
}

seed();
