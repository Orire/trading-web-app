"use client";

import { useEffect, useState, type ReactNode } from "react";
import { usePathname, useRouter } from "next/navigation";
import { getToken, getUsername, clearSession } from "@/lib/auth";

export default function AuthGate({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const [ready, setReady] = useState(false);
  const isLogin = pathname === "/login";

  useEffect(() => {
    const token = getToken();
    if (!token && !isLogin) {
      router.replace("/login");
      return;
    }
    if (token && isLogin) {
      router.replace("/");
      return;
    }
    setReady(true);
  }, [isLogin, pathname, router]);

  if (!ready) {
    return (
      <main className="mobile-shell pb-12">
        <div className="mx-auto max-w-md px-4 pt-10 text-sm text-slate-600">Loading...</div>
      </main>
    );
  }

  return (
    <>
      {!isLogin ? (
        <div className="flex items-center justify-end gap-3 px-4 pt-3 text-xs text-slate-600">
          <span>{getUsername()}</span>
          <button
            type="button"
            className="font-medium text-indigo-600"
            onClick={() => {
              clearSession();
              router.replace("/login");
            }}
          >
            Sign out
          </button>
        </div>
      ) : null}
      {children}
    </>
  );
}
