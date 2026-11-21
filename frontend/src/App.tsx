import { BrowserRouter, Route, Routes } from "react-router-dom";
import { SessionProvider, useSession } from "./session/SessionProvider";
import { StudentActivityPage } from "./features/student-activity/StudentActivityPage";
import { StudentJoinPage } from "./features/student-join/StudentJoinPage";
import { TeacherLoginPage } from "./features/teacher-auth/TeacherLoginPage";
import { TeacherConsole } from "./features/teacher-console/TeacherConsole";

export function StudentEntry() {
  const { role } = useSession();
  return role === "student" ? <StudentActivityPage /> : <StudentJoinPage />;
}

export function TeacherEntry() {
  const { role } = useSession();
  return role === "teacher" ? <TeacherConsole /> : <TeacherLoginPage />;
}

export function App() {
  return (
    <SessionProvider>
      <BrowserRouter>
        <Routes>
          <Route path="/" element={<StudentEntry />} />
          <Route path="/teacher" element={<TeacherEntry />} />
        </Routes>
      </BrowserRouter>
    </SessionProvider>
  );
}
