import { useState } from "react";
import { ApiError, apiFetch } from "../../api/http";
import { useSession } from "../../session/SessionProvider";
import { ErrorMessage } from "../../shared/components/ErrorMessage";

interface Pending {
  action: "rename" | "remove";
  code: string;
  newCode?: string;
}

export function GroupPanel() {
  const { groups, phase, token } = useSession();
  const [newGroup, setNewGroup] = useState("");
  const [renaming, setRenaming] = useState<string | null>(null);
  const [renameTo, setRenameTo] = useState("");
  const [pending, setPending] = useState<Pending | null>(null);
  const [error, setError] = useState<string | null>(null);

  const locked = phase !== "PREPARING";

  async function call(method: string, path: string, body?: unknown) {
    setError(null);
    try {
      // 清單更新由 WebSocket 的 groups_updated 推送
      await apiFetch(path, { method, body, token });
      return true;
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "發生未預期的錯誤，請稍後再試");
      return false;
    }
  }

  async function add() {
    if (await call("POST", "/api/groups", { code: newGroup })) setNewGroup("");
  }

  async function confirm() {
    if (!pending) return;
    const p = pending;
    setPending(null);
    const path = `/api/groups/${encodeURIComponent(p.code)}`;
    if (p.action === "remove") {
      await call("DELETE", path);
    } else if (await call("PATCH", path, { newCode: p.newCode })) {
      setRenaming(null);
      setRenameTo("");
    }
  }

  const pendingCount = pending ? (groups.find((g) => g.code === pending.code)?.memberCount ?? 0) : 0;

  return (
    <section aria-label="組別管理">
      <h2>組別</h2>
      <ul>
        {groups.map((g) => (
          <li key={g.code}>
            <span>{g.code}</span> <span aria-label={`${g.code} 人數`}>{g.memberCount} 人</span>
            <button disabled={locked} onClick={() => { setRenaming(g.code); setRenameTo(""); }}>
              改名 {g.code}
            </button>
            <button disabled={locked} onClick={() => setPending({ action: "remove", code: g.code })}>
              移除 {g.code}
            </button>
            {renaming === g.code && (
              <span>
                <input
                  aria-label="新代碼"
                  value={renameTo}
                  disabled={locked}
                  onChange={(e) => setRenameTo(e.target.value)}
                />
                <button
                  disabled={locked}
                  onClick={() => setPending({ action: "rename", code: g.code, newCode: renameTo })}
                >
                  送出改名
                </button>
              </span>
            )}
          </li>
        ))}
      </ul>
      <input
        aria-label="新增組別代碼"
        value={newGroup}
        disabled={locked}
        onChange={(e) => setNewGroup(e.target.value)}
      />
      <button disabled={locked} onClick={add}>
        新增組別
      </button>
      {locked && <p>只有在「準備中」才能修改組別代碼</p>}
      <ErrorMessage message={error} />
      {pending && (
        <div role="dialog" aria-label="確認操作">
          <p>
            組別 {pending.code} 目前有 {pendingCount} 人，已連線學生會被踢回加入畫面。
            確定要{pending.action === "remove" ? "移除" : "改名"}嗎？
          </p>
          <button onClick={confirm}>確認</button>
          <button onClick={() => setPending(null)}>取消</button>
        </div>
      )}
    </section>
  );
}
