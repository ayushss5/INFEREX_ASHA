import { BrowserRouter, Route, Routes } from "react-router-dom";
import { AshaApp } from "./asha/AshaApp";
import { SupervisorPage } from "./supervisor/SupervisorPage";

export function AppRoutes() {
  return (
    <Routes>
      <Route path="/supervisor" element={<SupervisorPage />} />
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
