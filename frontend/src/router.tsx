import { createBrowserRouter, Navigate } from "react-router";
import { Home, RouteError } from "./layout/Home";
import { Layout } from "./layout/Layout";
import { ApprovePage } from "./pages/Approve";
import { LeadsPage } from "./pages/Leads";
import { PhrasesPage } from "./pages/Phrases";
import { QuotePage, QuotesPage } from "./pages/Quotes";
import { SettingsPage } from "./pages/Settings";
import { TodayPage } from "./pages/Today";

// A data router, so useBlocker can hold navigation while there are unsaved edits.
export const router = createBrowserRouter([
  {
    path: "/",
    errorElement: <RouteError />,
    children: [
      { index: true, element: <Home /> },
      {
        path: "c/:campaign",
        element: <Layout />,
        children: [
          { index: true, element: <Navigate to="today" replace /> },
          { path: "today", element: <TodayPage /> },
          { path: "approve", element: <ApprovePage /> },
          { path: "leads", element: <LeadsPage /> },
          { path: "settings", element: <SettingsPage /> },
          { path: "phrases", element: <PhrasesPage /> },
        ],
      },
      {
        // 报价单 belongs to no campaign: the shell shows the campaign used last.
        path: "quotes",
        element: <Layout />,
        children: [
          { index: true, element: <QuotesPage /> },
          { path: ":run", element: <QuotePage /> },
        ],
      },
      { path: "*", element: <Navigate to="/" replace /> },
    ],
  },
]);
