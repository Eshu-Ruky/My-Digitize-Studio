"use client";
import { getApps, initializeApp, type FirebaseApp } from "firebase/app";
import { connectAuthEmulator, getAuth, type Auth } from "firebase/auth";

// Firebase web settings. These are public by design: they name the project
// and ship to every visitor. What protects data is the API's ownership checks
// and Firestore rules that deny every browser (firebase/firestore.rules).
//
// Firebase App Hosting supplies them at build time (FIREBASE_WEBAPP_CONFIG,
// mapped in next.config.ts); elsewhere set the NEXT_PUBLIC_FIREBASE_* values.
// Each is read by its full literal name so Next.js inlines it.
const config = {
  apiKey: process.env.NEXT_PUBLIC_FIREBASE_API_KEY ?? "",
  authDomain: process.env.NEXT_PUBLIC_FIREBASE_AUTH_DOMAIN ?? "",
  projectId: process.env.NEXT_PUBLIC_FIREBASE_PROJECT_ID ?? "",
  appId: process.env.NEXT_PUBLIC_FIREBASE_APP_ID ?? "",
};

export const firebaseConfigured = Boolean(config.apiKey && config.authDomain && config.projectId);

let app: FirebaseApp | null = null;

// Local testing only: the Firebase Auth emulator (firebase emulators:start).
const AUTH_EMULATOR = process.env.NEXT_PUBLIC_FIREBASE_AUTH_EMULATOR_HOST ?? "";

export function firebaseAuth(): Auth {
  if (!app) {
    app = getApps()[0] ?? initializeApp(config);
    if (AUTH_EMULATOR) connectAuthEmulator(getAuth(app), `http://${AUTH_EMULATOR}`, { disableWarnings: true });
  }
  return getAuth(app);
}
