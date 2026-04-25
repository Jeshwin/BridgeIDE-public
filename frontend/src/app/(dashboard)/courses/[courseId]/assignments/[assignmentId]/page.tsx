"use client";

import { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import Link from "next/link";
import { ArrowLeft, Loader2, RefreshCw } from "lucide-react";
import { Button } from "@/components/ui/button";
import {
  fetchCourseDetail,
  fetchAssignmentRoster,
  type CourseDetail,
  type AssignmentRoster,
} from "@/lib/doorman";
import { listProjectsForAssignment, type ProjectListItem } from "@/lib/foundry";
import { errMsg } from "@/lib/utils";

type Row = {
  key: string;
  label: string;
  sublabel: string | null;
  status: "Started" | "Not started";
  slug: string | null;
};

function buildRows(
  roster: AssignmentRoster,
  projects: ProjectListItem[],
): Row[] {
  if (roster.is_group_assignment) {
    const projectByGroup = new Map<number, ProjectListItem>();
    for (const p of projects) {
      if (p.group_canvas_id != null) projectByGroup.set(p.group_canvas_id, p);
    }
    const rows: Row[] = roster.groups.map((g) => {
      const p = projectByGroup.get(g.group_canvas_id);
      return {
        key: `group-${g.group_canvas_id}`,
        label: g.name,
        sublabel:
          g.members.length > 0
            ? g.members.map((m) => m.name).join(", ")
            : "No members",
        status: p ? "Started" : "Not started",
        slug: p?.slug ?? null,
      };
    });
    // Orphan defense: surface projects whose group is no longer in the roster
    const knownGids = new Set(roster.groups.map((g) => g.group_canvas_id));
    for (const p of projects) {
      if (p.group_canvas_id != null && !knownGids.has(p.group_canvas_id)) {
        rows.push({
          key: `orphan-group-${p.group_canvas_id}`,
          label: `Unknown group (id=${p.group_canvas_id})`,
          sublabel: p.owner?.display_name ?? null,
          status: "Started",
          slug: p.slug,
        });
      }
    }
    return rows;
  }

  const projectByCanvasId = new Map<number, ProjectListItem>();
  for (const p of projects) {
    if (p.owner?.canvas_id != null) projectByCanvasId.set(p.owner.canvas_id, p);
  }
  const rows: Row[] = roster.students.map((s) => {
    const p = projectByCanvasId.get(s.canvas_id);
    return {
      key: `student-${s.canvas_id}`,
      label: s.name,
      sublabel: s.email,
      status: p ? "Started" : "Not started",
      slug: p?.slug ?? null,
    };
  });
  // Orphan defense: solo projects with no canvas_id match (e.g. dev users)
  const knownCids = new Set(roster.students.map((s) => s.canvas_id));
  for (const p of projects) {
    if (p.group_canvas_id != null) continue;
    const cid = p.owner?.canvas_id;
    if (cid != null && knownCids.has(cid)) continue;
    rows.push({
      key: `orphan-${p.id}`,
      label: p.owner?.display_name ?? "Unknown student",
      sublabel: p.owner?.email ?? null,
      status: "Started",
      slug: p.slug,
    });
  }
  return rows;
}

export default function AssignmentInstructorPage() {
  const params = useParams();
  const courseId =
    typeof params.courseId === "string" ? parseInt(params.courseId, 10) : NaN;
  const assignmentId =
    typeof params.assignmentId === "string"
      ? parseInt(params.assignmentId, 10)
      : NaN;

  const [course, setCourse] = useState<CourseDetail | null>(null);
  const [projects, setProjects] = useState<ProjectListItem[] | null>(null);
  const [roster, setRoster] = useState<AssignmentRoster | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [refreshing, setRefreshing] = useState(false);
  const [reloadKey, setReloadKey] = useState(0);

  useEffect(() => {
    if (Number.isNaN(courseId) || Number.isNaN(assignmentId)) {
      setError("Invalid course or assignment");
      return;
    }
    setRefreshing(true);
    setError(null);
    let cancelled = false;
    (async () => {
      try {
        const detail = await fetchCourseDetail(courseId);
        if (cancelled) return;
        setCourse(detail);
        if (!detail.is_staff) {
          setError("You don't have access to this page");
          return;
        }
        // Serialized to avoid a Doorman token-refresh race when both calls
        // hit Canvas concurrently for the same user.
        const r = await fetchAssignmentRoster(courseId, assignmentId);
        if (cancelled) return;
        setRoster(r);
        const p = await listProjectsForAssignment(courseId, assignmentId);
        if (cancelled) return;
        setProjects(p);
      } catch (e) {
        if (!cancelled) setError(errMsg(e));
      } finally {
        if (!cancelled) setRefreshing(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [courseId, assignmentId, reloadKey]);

  const assignment = course?.assignments.find((a) => a.id === assignmentId);
  const rows = roster && projects ? buildRows(roster, projects) : [];

  return (
    <div>
      <Link href={`/courses/${courseId}`}>
        <Button variant="ghost" size="sm" className="gap-2 mb-4">
          <ArrowLeft className="size-4" />
          Back to assignments
        </Button>
      </Link>

      {error && <p className="text-destructive">{error}</p>}

      {!error && !course && (
        <div className="flex items-center gap-2 text-muted-foreground">
          <Loader2 className="size-5 animate-spin" />
          Loading…
        </div>
      )}

      {!error && course?.is_staff && (
        <>
          <div className="flex items-center justify-between mb-6">
            <div>
              <h1 className="text-2xl font-semibold">
                {assignment?.name ?? "Assignment"}
              </h1>
              <p className="text-sm text-muted-foreground">{course.course.name}</p>
            </div>
            <Button
              variant="ghost"
              size="sm"
              onClick={() => setReloadKey((k) => k + 1)}
              disabled={refreshing}
              className="gap-2"
            >
              <RefreshCw
                className={`size-4 ${refreshing ? "animate-spin" : ""}`}
              />
              Refresh
            </Button>
          </div>

          <div className="rounded-md border">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b bg-muted/50">
                  <th className="text-left font-medium p-3">
                    {roster?.is_group_assignment ? "Group" : "Student"}
                  </th>
                  <th className="text-left font-medium p-3">
                    {roster?.is_group_assignment ? "Members" : "Email"}
                  </th>
                  <th className="text-left font-medium p-3">Status</th>
                  <th className="text-right font-medium p-3">Workspace</th>
                </tr>
              </thead>
              <tbody>
                {rows.length === 0 && roster && projects ? (
                  <tr>
                    <td
                      colSpan={4}
                      className="p-6 text-center text-muted-foreground"
                    >
                      {roster.is_group_assignment
                        ? "No groups in this assignment"
                        : "No students enrolled"}
                    </td>
                  </tr>
                ) : (
                  rows.map((row) => (
                    <tr key={row.key} className="border-b last:border-0 hover:bg-muted/30">
                      <td className="p-3 font-medium">{row.label}</td>
                      <td className="p-3 text-muted-foreground">
                        {row.sublabel ?? "—"}
                      </td>
                      <td className="p-3">
                        <span
                          className={
                            row.status === "Started"
                              ? "text-emerald-600"
                              : "text-muted-foreground"
                          }
                        >
                          {row.status}
                        </span>
                      </td>
                      <td className="p-3 text-right">
                        {row.slug ? (
                          <Link
                            href={`/codespace?project=${encodeURIComponent(row.slug)}`}
                            className="text-primary hover:underline"
                          >
                            Open
                          </Link>
                        ) : (
                          <span className="text-muted-foreground">—</span>
                        )}
                      </td>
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
