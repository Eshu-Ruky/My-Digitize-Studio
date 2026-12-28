"use client";
import { useEffect, useState } from "react";
import { api, ApiError, type Job } from "@/lib/api";

const POLL_MS = 2000;

/** How far the API's clock is ahead of this device's, in milliseconds, as of this answer. */
export const clockOffset = (job: Job) => (job.server_time ? Date.parse(job.server_time) - Date.now() : 0);

/**
 * Follows one job until it is ready or has failed, asking every two seconds.
 * `offset` turns this device's clock into the API's (see lib/digitize-progress.ts).
 */
export function useJob(jobId: string | null) {
  const [state, setState] = useState<{ id: string; job: Job; offset: number } | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!jobId) return;
    let timer: ReturnType<typeof setTimeout>;
    let stopped = false;
    async function poll(id: string) {
      try {
        const job = await api.getJob(id);
        if (stopped) return;
        setState({ id, job, offset: clockOffset(job) });
        setError(null);
        if (job.status === "queued" || job.status === "processing") timer = setTimeout(() => void poll(id), POLL_MS);
      } catch (e) {
        if (stopped) return;
        if (e instanceof ApiError && e.status === 404) {
          setError("We can't find this design any more. Please upload it again.");
        } else {
          setError("We lost the connection. Retrying…");
          timer = setTimeout(() => void poll(id), POLL_MS * 2);
        }
      }
    }
    void poll(jobId);
    return () => {
      stopped = true;
      clearTimeout(timer);
    };
  }, [jobId]);

  const mine = state && state.id === jobId ? state : null;
  return { job: mine?.job ?? null, offset: mine?.offset ?? 0, error };
}
