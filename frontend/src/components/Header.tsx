"use client";

import { Moon, Sun } from "lucide-react";
import { useTheme } from "next-themes";
import { useEffect, useState } from "react";

// The header says what this is and nothing else. It used to carry a pulsing "Live"
// badge, a notification bell with a permanent red dot and a user avatar; none of them
// did anything, and a demo that shows controls that do nothing teaches a visitor to
// distrust the ones that do.
export default function Header() {
  const { theme, setTheme } = useTheme();
  const [mounted, setMounted] = useState(false);
  useEffect(() => setMounted(true), []);

  return (
    <header className="h-16 bg-white dark:bg-slate-900 border-b border-gray-200 dark:border-slate-700 flex items-center justify-between gap-4 px-6">
      <p className="text-sm text-gray-700 dark:text-gray-200">
        <span className="font-semibold">Public demo on synthetic data.</span>{" "}
        <span className="hidden sm:inline text-gray-500 dark:text-gray-400">
          Every customer, alert and transaction here is invented. Drafts are for a person to review; nothing is filed.
        </span>
      </p>

      <div className="flex items-center gap-4 shrink-0">
        <a
          href="https://github.com/PatrickAttankurugu/tracewell"
          target="_blank"
          rel="noopener noreferrer"
          className="text-sm text-blue-600 dark:text-blue-400 hover:underline"
        >
          Source
        </a>
        {mounted && (
          <button
            onClick={() => setTheme(theme === "dark" ? "light" : "dark")}
            className="p-2 text-gray-400 hover:text-gray-600 dark:hover:text-gray-200 transition-colors"
            aria-label="Toggle dark mode"
          >
            {theme === "dark" ? <Sun size={18} /> : <Moon size={18} />}
          </button>
        )}
      </div>
    </header>
  );
}
