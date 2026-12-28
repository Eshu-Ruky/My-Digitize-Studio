import type { NextConfig } from "next";

// Firebase App Hosting provides the web app's Firebase settings at build time
// as FIREBASE_WEBAPP_CONFIG (JSON). Copy them into the NEXT_PUBLIC_ names the
// browser code reads, unless those are set explicitly.
function firebaseEnv(): Record<string, string> {
  let fromHosting: Record<string, string> = {};
  try {
    fromHosting = JSON.parse(process.env.FIREBASE_WEBAPP_CONFIG || "{}");
  } catch {
    fromHosting = {};
  }
  const pick = (name: string, key: string) => process.env[name] || fromHosting[key] || "";
  return {
    NEXT_PUBLIC_FIREBASE_API_KEY: pick("NEXT_PUBLIC_FIREBASE_API_KEY", "apiKey"),
    NEXT_PUBLIC_FIREBASE_AUTH_DOMAIN: pick("NEXT_PUBLIC_FIREBASE_AUTH_DOMAIN", "authDomain"),
    NEXT_PUBLIC_FIREBASE_PROJECT_ID: pick("NEXT_PUBLIC_FIREBASE_PROJECT_ID", "projectId"),
    NEXT_PUBLIC_FIREBASE_APP_ID: pick("NEXT_PUBLIC_FIREBASE_APP_ID", "appId"),
  };
}

const nextConfig: NextConfig = {
  env: firebaseEnv(),
  // The Design Studio is the browser editor this site shares with Model Studio. It comes with
  // the CLI (`editor install`, see ARCHITECTURE.md); don't edit public/studio by hand. Serve its page at /studio.
  async rewrites() {
    return [{ source: "/studio", destination: "/studio/index.html" }];
  },
  images: {
    // Watermarked previews come from the public Cloud Storage previews bucket.
    remotePatterns: [{ protocol: "https", hostname: "storage.googleapis.com" }],
  },
};

export default nextConfig;
