import { BrowserRouter, Routes, Route } from "react-router-dom";
import Dashboard from "./pages/Dashboard";
import SiteDetail from "./pages/SiteDetail";
import "./styles.css";

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<Dashboard />} />
        <Route path="/site/:siteId" element={<SiteDetail />} />
      </Routes>
    </BrowserRouter>
  );
}
