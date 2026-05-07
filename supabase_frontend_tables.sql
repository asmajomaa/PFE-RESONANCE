-- SQL to create tables for frontend persistence in Supabase

-- ResoRooms table for students
CREATE TABLE IF NOT EXISTS public.resorooms (
  id UUID DEFAULT gen_random_uuid() PRIMARY KEY,
  user_id UUID REFERENCES auth.users ON DELETE CASCADE,
  title TEXT NOT NULL,
  img TEXT,
  created_at TIMESTAMP WITH TIME ZONE DEFAULT timezone('utc'::text, now()) NOT NULL
);

-- Enable RLS for resorooms
ALTER TABLE public.resorooms ENABLE ROW LEVEL SECURITY;

CREATE POLICY "Users can view their own resorooms" ON public.resorooms
  FOR SELECT USING (auth.uid() = user_id);

CREATE POLICY "Users can insert their own resorooms" ON public.resorooms
  FOR INSERT WITH CHECK (auth.uid() = user_id);

CREATE POLICY "Users can update their own resorooms" ON public.resorooms
  FOR UPDATE USING (auth.uid() = user_id);

CREATE POLICY "Users can delete their own resorooms" ON public.resorooms
  FOR DELETE USING (auth.uid() = user_id);


-- ResoClasses table for teachers and student enrollment
CREATE TABLE IF NOT EXISTS public.resoclasses (
  id UUID DEFAULT gen_random_uuid() PRIMARY KEY,
  teacher_id UUID REFERENCES auth.users ON DELETE CASCADE,
  title TEXT NOT NULL,
  img TEXT,
  created_at TIMESTAMP WITH TIME ZONE DEFAULT timezone('utc'::text, now()) NOT NULL
);

-- Enrollment table (junction for students and classes)
CREATE TABLE IF NOT EXISTS public.enrollments (
  id UUID DEFAULT gen_random_uuid() PRIMARY KEY,
  student_id UUID REFERENCES auth.users ON DELETE CASCADE,
  class_id UUID REFERENCES public.resoclasses(id) ON DELETE CASCADE,
  created_at TIMESTAMP WITH TIME ZONE DEFAULT timezone('utc'::text, now()) NOT NULL,
  UNIQUE(student_id, class_id)
);

-- Enable RLS for resoclasses and enrollments
ALTER TABLE public.resoclasses ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.enrollments ENABLE ROW LEVEL SECURITY;

CREATE POLICY "Classes are viewable by enrolled students or the teacher" ON public.resoclasses
  FOR SELECT USING (
    auth.uid() = teacher_id OR 
    EXISTS (SELECT 1 FROM public.enrollments WHERE class_id = resoclasses.id AND student_id = auth.uid())
  );

CREATE POLICY "Teachers can manage their own classes" ON public.resoclasses
  FOR ALL USING (auth.uid() = teacher_id);

CREATE POLICY "Students can view their own enrollments" ON public.enrollments
  FOR SELECT USING (auth.uid() = student_id);

CREATE POLICY "Students can enroll themselves" ON public.enrollments
  FOR INSERT WITH CHECK (auth.uid() = student_id);
