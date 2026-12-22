// Clerk, dressed in the workshop's colors: square corners, ink borders, pixel font on buttons.
import { ClerkProvider } from "@clerk/react";
import type { ReactNode } from "react";

const KEY = import.meta.env.VITE_CLERK_PUBLISHABLE_KEY;

const appearance = {
  variables: {
    colorPrimary: "#c4452f",
    colorDanger: "#8e2f20",
    colorSuccess: "#4b7d3a",
    colorBackground: "#fffbf0",
    colorForeground: "#2b2118",
    colorMutedForeground: "#6b5a48",
    colorInput: "#fffbf0",
    colorInputForeground: "#2b2118",
    colorNeutral: "#2b2118",
    // older names for the same settings, in case this version still reads them
    colorText: "#2b2118",
    colorTextSecondary: "#6b5a48",
    colorInputBackground: "#fffbf0",
    colorInputText: "#2b2118",
    fontFamily: '"IBM Plex Mono", ui-monospace, monospace',
    fontFamilyButtons: '"Jersey 10", ui-monospace, monospace',
    borderRadius: "0",
  },
  elements: {
    cardBox: "clerk-card",
    formButtonPrimary: "clerk-primary",
    socialButtonsBlockButton: "clerk-social",
    headerTitle: "clerk-title",
  },
};

export function AuthProvider({ children }: { children: ReactNode }) {
  if (!KEY) {
    return (
      <main className="container">
        <section className="card">
          <h1 className="card__title">Sign-in isn't set up</h1>
          <p>Set VITE_CLERK_PUBLISHABLE_KEY in frontend/.env.local (see .env.example) and restart the dev server.</p>
        </section>
      </main>
    );
  }
  return (
    <ClerkProvider publishableKey={KEY} appearance={appearance} afterSignOutUrl="/">
      {children}
    </ClerkProvider>
  );
}
