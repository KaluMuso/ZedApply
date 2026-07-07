"use client";

import { useCallback, useEffect, useState } from "react";
import { adminSkills, type SkillReviewSuggestion } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Pill } from "@/components/ui/pill";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { notify } from "@/lib/toast";
import { SkeletonTableRows } from "./shared";
import { AdminTableEmptyRow } from "@/components/admin/AdminTableTools";

function SimilarityBar({ value }: { value: number }) {
  const pct = Math.round(Math.min(1, Math.max(0, value)) * 100);
  return (
    <div className="flex items-center gap-2 min-w-[110px]">
      <div className="h-1.5 w-16 rounded-full bg-ink-muted/15 dark:bg-ink-dark-muted/20 overflow-hidden">
        <div
          className="h-full rounded-full bg-primary-500"
          style={{ width: `${pct}%` }}
          role="meter"
          aria-valuenow={pct}
          aria-valuemin={0}
          aria-valuemax={100}
          aria-label="Similarity"
        />
      </div>
      <span className="text-xs tabular-nums text-muted-foreground">{pct}%</span>
    </div>
  );
}

export function SkillsReviewTab({ token }: { token: string }) {
  const [rows, setRows] = useState<SkillReviewSuggestion[]>([]);
  const [loading, setLoading] = useState(true);
  const [busyId, setBusyId] = useState<string | null>(null);

  const load = useCallback(() => {
    setLoading(true);
    adminSkills
      .reviewQueue(token)
      .then((r) => setRows(r.suggestions))
      .catch((e) =>
        notify.error(e instanceof Error ? e.message : "Failed to load review queue")
      )
      .finally(() => setLoading(false));
  }, [token]);

  useEffect(() => {
    load();
  }, [load]);

  const removeRow = (candidateId: string) =>
    setRows((prev) => prev.filter((r) => r.candidate_id !== candidateId));

  const onMerge = async (row: SkillReviewSuggestion) => {
    setBusyId(row.candidate_id);
    try {
      const res = await adminSkills.merge(token, row.candidate_id, row.suggested_id);
      const moved = res.job_skills_moved + res.user_skills_moved;
      const deduped = res.job_skills_deduped + res.user_skills_deduped;
      notify.success(
        `Merged “${row.candidate_name}” into “${row.suggested_name}” — ${moved} repointed, ${deduped} deduped`
      );
      removeRow(row.candidate_id);
    } catch (e) {
      notify.error(e instanceof Error ? e.message : "Merge failed");
    } finally {
      setBusyId(null);
    }
  };

  // "Create new" keeps the candidate as its own canonical: the server
  // records the dismissal so the pair never resurfaces in the queue.
  const onCreateNew = async (row: SkillReviewSuggestion) => {
    setBusyId(row.candidate_id);
    try {
      await adminSkills.dismiss(token, row.candidate_id);
      notify.success(`“${row.candidate_name}” kept as its own canonical`);
      removeRow(row.candidate_id);
    } catch (e) {
      notify.error(e instanceof Error ? e.message : "Dismiss failed");
    } finally {
      setBusyId(null);
    }
  };

  // "Skip" defers the decision: hide the row for this session only.
  const onSkip = (row: SkillReviewSuggestion) => removeRow(row.candidate_id);

  return (
    <Card>
      <CardContent className="p-0">
        <div className="flex flex-wrap items-center justify-between gap-2 p-3 border-b border-border">
          <p className="text-xs text-muted-foreground">
            Suggested duplicate skills from parsing. Merge repoints job and user
            skill rows; Create new keeps the candidate as its own canonical.
          </p>
          <Button variant="outline" size="sm" onClick={load} disabled={loading}>
            Refresh
          </Button>
        </div>
        <div className="overflow-x-auto">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Parsed candidate</TableHead>
                <TableHead>Suggested canonical</TableHead>
                <TableHead>Similarity</TableHead>
                <TableHead>Method</TableHead>
                <TableHead>Occurrences</TableHead>
                <TableHead className="text-right">Actions</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {loading && (
                <SkeletonTableRows
                  rows={5}
                  widths={["w-28", "w-28", "w-24", "w-14", "w-10", "w-40"]}
                />
              )}
              {!loading && rows.length === 0 && (
                <AdminTableEmptyRow
                  colSpan={6}
                  title="Review queue is empty"
                  description="No duplicate-skill suggestions right now. New parsed skills appear here when they closely match an existing canonical."
                />
              )}
              {!loading &&
                rows.map((row) => (
                  <TableRow key={row.candidate_id}>
                    <TableCell className="font-medium max-w-[220px] truncate" title={row.candidate_name}>
                      {row.candidate_name}
                    </TableCell>
                    <TableCell className="max-w-[220px] truncate" title={row.suggested_name}>
                      <span className="text-muted-foreground mr-1.5">→</span>
                      {row.suggested_name}
                    </TableCell>
                    <TableCell>
                      <SimilarityBar value={row.similarity} />
                    </TableCell>
                    <TableCell>
                      <Pill variant={row.method === "trgm" ? "green" : "copper"}>
                        {row.method}
                      </Pill>
                    </TableCell>
                    <TableCell className="tabular-nums">{row.occurrences}</TableCell>
                    <TableCell className="text-right">
                      <div className="flex justify-end gap-1.5">
                        <Button
                          size="sm"
                          onClick={() => onMerge(row)}
                          disabled={busyId === row.candidate_id}
                        >
                          Merge
                        </Button>
                        <Button
                          size="sm"
                          variant="outline"
                          onClick={() => onCreateNew(row)}
                          disabled={busyId === row.candidate_id}
                        >
                          Create new
                        </Button>
                        <Button
                          size="sm"
                          variant="ghost"
                          onClick={() => onSkip(row)}
                          disabled={busyId === row.candidate_id}
                        >
                          Skip
                        </Button>
                      </div>
                    </TableCell>
                  </TableRow>
                ))}
            </TableBody>
          </Table>
        </div>
      </CardContent>
    </Card>
  );
}
