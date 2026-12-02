import { Navigate, Route, Routes } from "react-router-dom"

import { getToken } from "./api.ts"
import { AppealNewPage, AppealPage, AppealsPage } from "./pages/appeals.tsx"
import { CallsPage } from "./pages/calls.tsx"
import { CashPage } from "./pages/cash.tsx"
import { CompaniesPage, CompanyPage, ContactPage, ContactsPage } from "./pages/contacts.tsx"
import { DealPage, DealsPage } from "./pages/deals.tsx"
import { DashboardPage } from "./pages/dashboard.tsx"
import { DistributionPage } from "./pages/distribution.tsx"
import { SiteChatPage, SiteChatThreadPage } from "./pages/chat.tsx"
import { FeedbackPage, FeedbackThreadPage } from "./pages/feedback.tsx"
import { MessagesPage } from "./pages/messages.tsx"
import { ProductCatalogPage } from "./pages/product-catalog.tsx"
import { DirectoriesPage } from "./pages/directories.tsx"
import { KpiPage } from "./pages/kpi.tsx"
import { LoginPage } from "./pages/login.tsx"
import { LogisticsPage } from "./pages/logistics.tsx"
import { OrderNewPage, OrderPage, OrdersPage } from "./pages/orders.tsx"
import { Shell } from "./shell.tsx"

function Guard() {
  if (!getToken()) return <Navigate to="/login" replace />
  return <Shell />
}

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route path="/feedback" element={<FeedbackPage />} />
      <Route path="/feedback/:token" element={<FeedbackThreadPage />} />
      <Route path="/chat" element={<SiteChatPage />} />
      <Route path="/chat/:token" element={<SiteChatThreadPage />} />
      <Route element={<Guard />}>
        <Route index element={<DashboardPage />} />
        <Route path="calls" element={<CallsPage />} />
        <Route path="messages" element={<MessagesPage />} />
        <Route path="appeals" element={<AppealsPage />} />
        <Route path="distribution" element={<DistributionPage />} />
        <Route path="appeals/new" element={<AppealNewPage />} />
        <Route path="appeals/:id" element={<AppealPage />} />
        <Route path="contacts" element={<ContactsPage />} />
        <Route path="contacts/:id" element={<ContactPage />} />
        <Route path="companies" element={<CompaniesPage />} />
        <Route path="companies/:id" element={<CompanyPage />} />
        <Route path="deals" element={<DealsPage />} />
        <Route path="deals/:id" element={<DealPage />} />
        <Route path="orders" element={<OrdersPage />} />
        <Route path="cash" element={<CashPage />} />
        <Route path="kpi" element={<KpiPage />} />
        <Route path="orders/new" element={<OrderNewPage />} />
        <Route path="orders/:id" element={<OrderPage />} />
        <Route path="logistics" element={<LogisticsPage />} />
        <Route path="directories" element={<DirectoriesPage />} />
        <Route path="catalog" element={<ProductCatalogPage />} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  )
}
