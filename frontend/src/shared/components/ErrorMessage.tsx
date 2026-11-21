export function ErrorMessage({ message }: { message: string | null | undefined }) {
  if (!message) return null;
  return <p role="alert">{message}</p>;
}
