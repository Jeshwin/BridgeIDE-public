"use client";

import { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import Link from "next/link";
import { ArrowLeft, Loader2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { fetchCourseDetail, type CourseDetail } from "@/lib/doorman";
import { errMsg } from "@/lib/utils";
import CreateEnvironmentButton from "@/components/dashboard/createenvironment";

function BackLink() {
  return (
    <Link href="/home">
      <Button variant="ghost" size="sm" className="gap-2 mb-4">
        <ArrowLeft className="size-4" />
        Back to courses
      </Button>
    </Link>
  );
}

export default function CoursePage() {
  const params = useParams();
  const courseId = typeof params.courseId === "string" ? parseInt(params.courseId, 10) : NaN;
  const [data, setData] = useState<CourseDetail | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (Number.isNaN(courseId)) {
      setError("Invalid course");
      return;
    }
    fetchCourseDetail(courseId).then(setData).catch((e) => setError(errMsg(e)));
  }, [courseId]);

  const invalid = Number.isNaN(courseId);
  const message = invalid ? "Invalid course" : error;

  return (
    <div>
      <BackLink />
      {message && <p className="text-destructive">{message}</p>}
      {!message && !data && (
        <div className="flex items-center gap-2 text-muted-foreground">
          <Loader2 className="size-5 animate-spin" />
          Loading…
        </div>
      )}
      {!message && data && (
        <>
          <div className="flex items-center justify-between mb-6">
            <h1 className="text-2xl font-semibold">{data.course.name}</h1>
            {data.is_teacher && (
              <CreateEnvironmentButton courseId={courseId} />
            )}
          </div>
          <div className="rounded-md border">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b bg-muted/50">
                  <th className="text-left font-medium p-3">Assignment</th>
                  <th className="text-left font-medium p-3">Group</th>
                  <th className="text-left font-medium p-3">Due</th>
                </tr>
              </thead>
              <tbody>
                {data.assignments.length === 0 ? (
                  <tr>
                    <td colSpan={3} className="p-6 text-center text-muted-foreground">
                      No assignments
                    </td>
                  </tr>
                ) : (
                  data.assignments.map((a) => (
                    <tr key={a.id} className="border-b last:border-0 hover:bg-muted/30">
                      <td className="p-3">
                        <Link
                          href={`/codespace?course=${courseId}&assignment=${a.id}`}
                          className="font-medium text-primary hover:underline"
                        >
                          {a.name}
                        </Link>
                      </td>
                      <td className="p-3 text-muted-foreground">{a.group_name}</td>
                      <td className="p-3 text-muted-foreground">{a.due_at}</td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </>
      )}
    </div>
  );
}
