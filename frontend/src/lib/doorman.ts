import { getAccessToken } from "@/lib/auth";
import { API } from "@/lib/api";

async function doormanFetch(path: string): Promise<Response> {
  const token = getAccessToken();
  if (!token) throw new Error("Not authenticated");
  return fetch(`${API.doorman}${path}`, { headers: { Authorization: `Bearer ${token}` } });
}

export type Course = {
  id: number;
  name: string;
  course_code: string | null;
  role: string;
};

export type Assignment = {
  id: number;
  name: string;
  due_at: string;
  group_name: string;
  group_canvas_id: number | null;
};

export type CourseDetail = {
  course: { id: number; name: string; course_code: string | null };
  assignments: Assignment[];
  is_teacher: boolean;
};

async function get<T>(path: string): Promise<T> {
  const r = await doormanFetch(path);
  if (!r.ok) throw new Error(r.status === 401 ? "Sign in again" : "Failed to load");
  return r.json();
}

export type User = {
  id: string;
  email: string;
  username: string;
  display_name: string | null;
  is_teacher: boolean;
};

export const fetchCourses = () => get<Course[]>("/api/courses");
export const fetchCourseDetail = (courseId: number) =>
  get<CourseDetail>(`/api/courses/${courseId}`);
export const fetchMe = () => get<User>("/me");
