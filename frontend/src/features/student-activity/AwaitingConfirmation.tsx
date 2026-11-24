/**
 * 已結束：學生只看到「老師確認中」。這個元件不讀取任何 view 內容，
 * 所以即使收到的資料夾帶了答案也不會顯示（連本組答案也沒有，clarify Q2）。
 */
export function AwaitingConfirmation() {
  return <p>老師確認中</p>;
}
