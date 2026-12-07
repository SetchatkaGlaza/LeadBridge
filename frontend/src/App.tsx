import { lazy, Suspense } from "react";
import { Route, Routes } from "react-router";

const AdminApp = lazy(() => import("./admin/AdminApp"));
const Home = lazy(() => import("./pages/Home"));
const Demo = lazy(() => import("./pages/Demo"));
const Avito = lazy(() => import("./pages/Avito"));
const Bitrix = lazy(() => import("./pages/Bitrix"));

const Loading = () => <div className="p-10 text-slate-400">Загрузка…</div>;

export default function App() {
  return (
    <Suspense fallback={<Loading />}>
      <Routes>
        <Route path="/admin/*" element={<AdminApp />} />
        <Route path="/demo" element={<Demo />} />
        <Route path="/avito" element={<Avito />} />
        <Route path="/bitrix" element={<Bitrix />} />
        <Route path="/bitrix/lead/:id" element={<Bitrix />} />
        <Route path="*" element={<Home />} />
      </Routes>
    </Suspense>
  );
}
