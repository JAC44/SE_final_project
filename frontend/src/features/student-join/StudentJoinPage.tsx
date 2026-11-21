import { useState, type FormEvent } from "react";
import { ApiError, apiFetch } from "../../api/http";
import { useSession, type StudentJoinResponse } from "../../session/SessionProvider";
import { ErrorMessage } from "../../shared/components/ErrorMessage";

export function StudentJoinPage() {
  const { startStudentSession, notice } = useSession();
  const [code, setCode] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    if (code.trim() === "") {
      setError("請輸入組別代碼");
      return;
    }
    setBusy(true);
    try {
      const res = await apiFetch<StudentJoinResponse>("/api/students/join", {
        method: "POST",
        body: { groupCode: code },
      });
      startStudentSession(res);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "發生未預期的錯誤，請稍後再試");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main>
      <h1>加入組別</h1>
      {notice && <p role="status">{notice}</p>}
      <form onSubmit={onSubmit}>
        <label>
          組別代碼
          <input value={code} onChange={(e) => setCode(e.target.value)} autoComplete="off" />
        </label>
        <button type="submit" disabled={busy}>
          加入
        </button>
      </form>
      <ErrorMessage message={error} />
    </main>
  );
}
