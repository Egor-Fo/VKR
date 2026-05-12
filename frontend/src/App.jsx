import { Navigate, Route, Routes } from "react-router-dom";
import ProtectedLayout from "./components/ProtectedLayout.jsx";
import LoginPage from "./pages/LoginPage.jsx";
import QuizEditorPage from "./pages/QuizEditorPage.jsx";
import QuizListPage from "./pages/QuizListPage.jsx";
import RegisterPage from "./pages/RegisterPage.jsx";

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route path="/register" element={<RegisterPage />} />
      <Route element={<ProtectedLayout />}>
        <Route path="/" element={<QuizListPage />} />
        <Route path="/quiz/:quizId" element={<QuizEditorPage />} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
