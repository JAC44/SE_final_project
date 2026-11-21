import { BrowserRouter, Route, Routes } from "react-router-dom";
import { SessionProvider } from "./session/SessionProvider";

// 佔位元件：US1／US2 會以實際畫面取代
function StudentEntryPlaceholder() {
  return <h1>學生入口</h1>;
}

function TeacherEntryPlaceholder() {
  return <h1>老師入口</h1>;
}

export function App() {
  return (
    <SessionProvider>
      <BrowserRouter>
        <Routes>
          <Route path="/" element={<StudentEntryPlaceholder />} />
          <Route path="/teacher" element={<TeacherEntryPlaceholder />} />
        </Routes>
      </BrowserRouter>
    </SessionProvider>
  );
}
