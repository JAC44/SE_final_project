import { useState, type FormEvent } from "react";
import { ApiError, apiFetch } from "../../api/http";
import { useSession, type TeacherLoginResponse } from "../../session/SessionProvider";
import { ErrorMessage } from "../../shared/components/ErrorMessage";

export function TeacherLoginPage() {
  const { startTeacherSession, notice } = useSession();
  const [account, setAccount] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      const res = await apiFetch<TeacherLoginResponse>("/api/auth/teacher/login", {
        method: "POST",
        body: { account, password },
      });
      startTeacherSession(res);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "發生未預期的錯誤，請稍後再試");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main>
      <h1>老師登入</h1>
      {notice && <p role="status">{notice}</p>}
      <form onSubmit={onSubmit}>
        <label>
          帳號
          <input value={account} onChange={(e) => setAccount(e.target.value)} autoComplete="off" />
        </label>
        <label>
          密碼
          <input
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            autoComplete="off"
          />
        </label>
        <button type="submit" disabled={busy}>
          登入
        </button>
      </form>
      <ErrorMessage message={error} />
      <small>示範帳密僅供本機示範使用</small>
    </main>
  );
}
