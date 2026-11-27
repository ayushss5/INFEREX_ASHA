import { BrowserRouter, Route, Routes } from "react-router-dom";
import { AshaApp } from "./asha/AshaApp";

function SupervisorPlaceholder() {
  return <main><h1>Bolo ASHA — Supervisor</h1></main>;
}

export function AppRoutes() {
  return (
    <Routes>
      <Route path="/supervisor" element={<SupervisorPlaceholder />} />
      <Route path="*" element={<AshaApp />} />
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
