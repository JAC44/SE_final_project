import { render } from "@testing-library/react";
import { useEffect, type ReactElement } from "react";
import type { GroupSummary, Phase } from "../api/types";
import { SessionProvider, useSession } from "../session/SessionProvider";

interface Seed {
  role: "teacher" | "student";
  phase?: Phase;
  group?: string;
  groups?: GroupSummary[];
}

function Seeder({ seed }: { seed: Seed }) {
  const s = useSession();
  useEffect(() => {
    const phase = seed.phase ?? "PREPARING";
    if (seed.role === "teacher") {
      s.startTeacherSession({ sessionToken: "t-token", role: "teacher", phase, groups: seed.groups ?? [] });
    } else {
      s.startStudentSession({
        sessionToken: "s-token",
        role: "student",
        group: seed.group ?? "Group1",
        phase,
      });
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  return null;
}

export function renderWithSession(ui: ReactElement, seed: Seed) {
  return render(
    <SessionProvider>
      <Seeder seed={seed} />
      {ui}
    </SessionProvider>,
  );
}

export function mockFetchOnce(status: number, body: unknown) {
  const fn = vi.fn().mockResolvedValue(
    new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } }),
  );
  vi.stubGlobal("fetch", fn);
  return fn;
}
