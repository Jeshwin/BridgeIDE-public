"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { BookOpen, ChevronRight, Loader2 } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Card, CardHeader } from "@/components/ui/card";
import Greeting from "@/components/dashboard/home/greeting";
import { fetchCourses, type Course } from "@/lib/doorman";
import { errMsg } from "@/lib/utils";

export default function HomePage() {
  const [courses, setCourses] = useState<Course[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    fetchCourses().then(setCourses).catch((e) => setError(errMsg(e)));
  }, []);

  return (
    <div>
      <Greeting />
      {error && <p className="text-destructive mt-2">{error}</p>}
      {!error && courses === null && (
        <div className="flex items-center gap-2 mt-4 text-muted-foreground">
          <Loader2 className="size-5 animate-spin" />
          Loading courses…
        </div>
      )}
      {!error && courses && (
        <>
          <p className="text-muted-foreground mt-1">Select a course to view assignments.</p>
          <div className="mt-6">
            <h2 className="text-xl font-semibold mb-3">Courses</h2>
            {courses.length === 0 ? (
              <p className="text-muted-foreground">No courses</p>
            ) : (
              <ul className="space-y-2">
                {courses.map((c) => (
                  <li key={c.id}>
                    <Card className="transition-colors hover:bg-muted/50">
                      <CardHeader className="py-4 px-6 flex flex-row items-center justify-between gap-2">
                        <Link
                          href={`/courses/${c.id}`}
                          className="flex min-w-0 flex-1 items-center gap-3"
                        >
                          <BookOpen className="size-5 shrink-0 text-muted-foreground" />
                          <div className="min-w-0">
                            <p className="font-medium truncate">{c.name}</p>
                            {c.course_code && (
                              <p className="text-sm text-muted-foreground truncate">{c.course_code}</p>
                            )}
                          </div>
                          <Badge variant="secondary" className="shrink-0">
                            {c.role}
                          </Badge>
                          <ChevronRight className="size-5 shrink-0 text-muted-foreground" />
                        </Link>
                      </CardHeader>
                    </Card>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </>
      )}
    </div>
  );
}
