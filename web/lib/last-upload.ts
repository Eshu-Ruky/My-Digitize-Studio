/**
 * The last design this browser sent, kept in memory only, so a failed preview
 * can be tried again at another size or mode without choosing the file again.
 * Gone after a page reload; the failure page then offers a fresh upload.
 */
let last: { jobId: string; form: FormData } | null = null;

export function rememberUpload(jobId: string, form: FormData) {
  last = { jobId, form };
}

/** A copy of the form that made this job, with some fields changed. */
export function retryForm(jobId: string, changes: Record<string, string | null>): FormData | null {
  if (!last || last.jobId !== jobId) return null;
  const form = new FormData();
  for (const [k, v] of last.form.entries()) form.append(k, v);
  for (const [k, v] of Object.entries(changes)) {
    if (v === null) form.delete(k);
    else form.set(k, v);
  }
  return form;
}
