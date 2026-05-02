"use client";

import { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import Link from "next/link";
import { ArrowLeft, Check, ChevronsUpDown, Loader2, Settings2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import {
  Popover,
  PopoverContent,
  PopoverTrigger,
} from "@/components/ui/popover";
import {
  Command,
  CommandEmpty,
  CommandGroup,
  CommandInput,
  CommandItem,
  CommandList,
} from "@/components/ui/command";
import { fetchCourseDetail, type CourseDetail, type Assignment } from "@/lib/doorman";
import {
  fetchEnvironments,
  fetchAssignmentEnvironment,
  setAssignmentEnvironment,
  type Environment,
} from "@/lib/foundry";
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

function SetEnvironmentPopover({
  courseId,
  assignment,
  environments,
  currentEnvId,
  onSet,
}: {
  courseId: number;
  assignment: Assignment;
  environments: Environment[];
  currentEnvId: string | null;
  onSet: (envId: string) => void;
}) {
  const [open, setOpen] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const current = environments.find((e) => e.id === currentEnvId);

  async function handleSelect(envId: string) {
    setSaving(true);
    setError(null);
    try {
      await setAssignmentEnvironment(courseId, assignment.id, envId);
      onSet(envId);
      setOpen(false);
    } catch (e) {
      setError(errMsg(e));
    } finally {
      setSaving(false);
    }
  }

  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger asChild>
        <Button variant="ghost" size="sm" className="h-7 gap-1.5 text-xs text-muted-foreground">
          <Settings2 className="size-3.5" />
          {current ? current.name : "Set environment"}
          <ChevronsUpDown className="size-3 opacity-50" />
        </Button>
      </PopoverTrigger>
      <PopoverContent className="p-0 w-64" align="end">
        <Command>
          <CommandInput placeholder="Search environments…" className="h-8 text-xs" />
          <CommandList>
            <CommandEmpty className="py-4 text-xs text-center text-muted-foreground">
              No environments found.
            </CommandEmpty>
            <CommandGroup>
              {environments.map((env) => (
                <CommandItem
                  key={env.id}
                  value={env.name}
                  onSelect={() => handleSelect(env.id)}
                  disabled={saving || env.build_status !== "ready"}
                  className="text-xs gap-2"
                >
                  <Check
                    className={`size-3.5 shrink-0 ${env.id === currentEnvId ? "opacity-100" : "opacity-0"}`}
                  />
                  <span className="flex-1 truncate">{env.name}</span>
                  <span className="text-muted-foreground shrink-0">
                    {env.language} {env.language_version}
                  </span>
                  {env.build_status !== "ready" && (
                    <span
                      className={`shrink-0 text-[10px] uppercase ${
                        env.build_status === "failed" ? "text-destructive" : "text-muted-foreground"
                      }`}
                    >
                      {env.build_status}
                    </span>
                  )}
                </CommandItem>
              ))}
            </CommandGroup>
          </CommandList>
        </Command>
        {error && (
          <p className="text-xs text-destructive px-3 pb-2">{error}</p>
        )}
      </PopoverContent>
    </Popover>
  );
}

export default function CoursePage() {
  const params = useParams();
  const courseId = typeof params.courseId === "string" ? parseInt(params.courseId, 10) : NaN;
  const [data, setData] = useState<CourseDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [environments, setEnvironments] = useState<Environment[]>([]);
  // Map of assignment_id → environment_id (null = none set)
  const [assignmentEnvs, setAssignmentEnvs] = useState<Record<number, string | null>>({});

  useEffect(() => {
    if (Number.isNaN(courseId)) {
      setError("Invalid course");
      return;
    }
    fetchCourseDetail(courseId).then(setData).catch((e) => setError(errMsg(e)));
  }, [courseId]);

  // Once we know if the user is a teacher, load their environments
  useEffect(() => {
    if (!data?.is_teacher) return;
    fetchEnvironments().then(setEnvironments).catch(() => {});
  }, [data?.is_teacher]);

  // Load the currently-assigned environment for each assignment
  useEffect(() => {
    if (!data) return;
    const map: Record<number, string | null> = {};
    Promise.all(
      data.assignments.map((a) =>
        fetchAssignmentEnvironment(courseId, a.id)
          .then((env) => { map[a.id] = env?.id ?? null; })
          .catch(() => { map[a.id] = null; })
      )
    ).then(() => setAssignmentEnvs(map));
  }, [data, courseId]);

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
              <CreateEnvironmentButton
                onSuccess={() => fetchEnvironments().then(setEnvironments).catch(() => {})}
              />
            )}
          </div>
          <div className="rounded-md border">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b bg-muted/50">
                  <th className="text-left font-medium p-3">Assignment</th>
                  <th className="text-left font-medium p-3">Group</th>
                  <th className="text-left font-medium p-3">Due</th>
                  {data.is_teacher && (
                    <th className="text-right font-medium p-3">Environment</th>
                  )}
                </tr>
              </thead>
              <tbody>
                {data.assignments.length === 0 ? (
                  <tr>
                    <td colSpan={data.is_teacher ? 4 : 3} className="p-6 text-center text-muted-foreground">
                      No assignments
                    </td>
                  </tr>
                ) : (
                  data.assignments.map((a) => (
                    <tr key={a.id} className="border-b last:border-0 hover:bg-muted/30">
                      <td className="p-3">
                        <Link
                          href={
                            data.is_staff
                              ? `/courses/${courseId}/assignments/${a.id}`
                              : `/codespace?course=${courseId}&assignment=${a.id}${a.group_canvas_id != null ? `&group=${a.group_canvas_id}` : ""}`
                          }
                          className="font-medium text-primary hover:underline"
                        >
                          {a.name}
                        </Link>
                      </td>
                      <td className="p-3 text-muted-foreground">{a.group_name}</td>
                      <td className="p-3 text-muted-foreground">{a.due_at}</td>
                      {data.is_teacher && (
                        <td className="p-3 text-right">
                          <SetEnvironmentPopover
                            courseId={courseId}
                            assignment={a}
                            environments={environments}
                            currentEnvId={assignmentEnvs[a.id] ?? null}
                            onSet={(envId) =>
                              setAssignmentEnvs((prev) => ({ ...prev, [a.id]: envId }))
                            }
                          />
                        </td>
                      )}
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
