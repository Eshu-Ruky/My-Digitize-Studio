"use client";
import dynamic from "next/dynamic";

/** The studio draws with the browser's canvas and keeps its design in the browser, so it loads there only. */
const Editor = dynamic(() => import("./Editor"), {
  ssr: false,
  loading: () => <p className="studio-loading" role="status">Opening the studio…</p>,
});

export function StudioLoader() {
  return (
    <>
      <Editor />
      <noscript>
        <p className="studio-loading">The studio needs JavaScript to draw stitches. The order form on the home page works without it for uploads.</p>
      </noscript>
    </>
  );
}
