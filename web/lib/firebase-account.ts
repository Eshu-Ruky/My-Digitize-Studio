"use client";
import { sendEmailVerification } from "firebase/auth";
import { firebaseAuth, firebaseConfigured } from "./firebase";

/**
 * Fetch a fresh sign-in proof. The proof carries "email confirmed", and the one in hand
 * was made before the customer clicked the link in their email.
 */
export async function refreshSignIn(): Promise<void> {
  if (!firebaseConfigured) return;
  const user = firebaseAuth().currentUser;
  if (!user) return;
  await user.reload();
  await user.getIdToken(true);
}

/** Send the "confirm your email address" link again. */
export async function resendConfirmation(): Promise<void> {
  if (!firebaseConfigured) return;
  const user = firebaseAuth().currentUser;
  if (user) await sendEmailVerification(user);
}
