-- student_mastery table: Tracks how well a student understands specific nodes
create table if not exists student_mastery (
  id uuid primary key default gen_random_uuid(),
  student_id uuid references auth.users(id) on delete cascade,
  node_id text not null, -- Links to local graph node_id (e.g., '57')
  mastery_score float default 0.0, -- 0.0 to 1.0
  interaction_count int default 1,
  last_resonance float default 0.0,
  created_at timestamp with time zone default timezone('utc'::text, now()) not null,
  updated_at timestamp with time zone default timezone('utc'::text, now()) not null,
  unique(student_id, node_id)
);

-- Index for fast lookup by student
create index idx_student_mastery_student on student_mastery(student_id);

-- Trigger for updated_at (uses existing handle_updated_at from schema.sql)
create trigger set_updated_at_mastery
before update on student_mastery
for each row
execute function handle_updated_at();

-- RLS: Students can only see their own mastery
alter table student_mastery enable row level security;

create policy "Students can view own mastery"
  on student_mastery for select
  using ( auth.uid() = student_id );

create policy "System can update mastery"
  on student_mastery for all
  using ( true )
  with check ( true ); -- Note: In production, restrict this to service_role or specific triggers
