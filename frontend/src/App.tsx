import { BrowserRouter, Route, Routes } from "react-router-dom";

export function AppRoutes() {
  return (
    <Routes>
      <Route path="/supervisor" element={<main><h1>Bolo ASHA — Supervisor</h1></main>} />
      <Route path="*" element={<main><h1>Bolo ASHA</h1></main>} />
    </Routes>
  );
}

export default function App() {
  return (
    <BrowserRouter>
      <AppRoutes />
    </BrowserRouter>
  );
}
