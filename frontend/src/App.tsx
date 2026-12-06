import { Component, lazy, Suspense, type ReactNode } from "react"
import { Navigate, Route, Routes } from "react-router-dom"

import { getToken } from "./api.ts"
import { LoadError, Loading } from "./components/bits.tsx"
import { Shell } from "./shell.tsx"

const AppealNewPage = lazy(() => import("./pages/appeals.tsx").then((module) => ({ default: module.AppealNewPage })))
const AppealPage = lazy(() => import("./pages/appeals.tsx").then((module) => ({ default: module.AppealPage })))
const AppealsPage = lazy(() => import("./pages/appeals.tsx").then((module) => ({ default: module.AppealsPage })))
const CallsPage = lazy(() => import("./pages/calls.tsx").then((module) => ({ default: module.CallsPage })))
const CashPage = lazy(() => import("./pages/cash.tsx").then((module) => ({ default: module.CashPage })))
const CompaniesPage = lazy(() => import("./pages/contacts.tsx").then((module) => ({ default: module.CompaniesPage })))
const CompanyPage = lazy(() => import("./pages/contacts.tsx").then((module) => ({ default: module.CompanyPage })))
const ContactPage = lazy(() => import("./pages/contacts.tsx").then((module) => ({ default: module.ContactPage })))
const ContactsPage = lazy(() => import("./pages/contacts.tsx").then((module) => ({ default: module.ContactsPage })))
const DealPage = lazy(() => import("./pages/deals.tsx").then((module) => ({ default: module.DealPage })))
const DealsPage = lazy(() => import("./pages/deals.tsx").then((module) => ({ default: module.DealsPage })))
const DashboardPage = lazy(() => import("./pages/dashboard.tsx").then((module) => ({ default: module.DashboardPage })))
const DistributionPage = lazy(() => import("./pages/distribution.tsx").then((module) => ({ default: module.DistributionPage })))
const SiteChatPage = lazy(() => import("./pages/chat.tsx").then((module) => ({ default: module.SiteChatPage })))
const SiteChatThreadPage = lazy(() => import("./pages/chat.tsx").then((module) => ({ default: module.SiteChatThreadPage })))
const FeedbackPage = lazy(() => import("./pages/feedback.tsx").then((module) => ({ default: module.FeedbackPage })))
const FeedbackThreadPage = lazy(() => import("./pages/feedback.tsx").then((module) => ({ default: module.FeedbackThreadPage })))
const MessagesPage = lazy(() => import("./pages/messages.tsx").then((module) => ({ default: module.MessagesPage })))
const ProductCatalogPage = lazy(() => import("./pages/product-catalog.tsx").then((module) => ({ default: module.ProductCatalogPage })))
const DirectoriesPage = lazy(() => import("./pages/directories.tsx").then((module) => ({ default: module.DirectoriesPage })))
const KpiPage = lazy(() => import("./pages/kpi.tsx").then((module) => ({ default: module.KpiPage })))
const LoginPage = lazy(() => import("./pages/login.tsx").then((module) => ({ default: module.LoginPage })))
const LogisticsPage = lazy(() => import("./pages/logistics.tsx").then((module) => ({ default: module.LogisticsPage })))
const OrderNewPage = lazy(() => import("./pages/orders.tsx").then((module) => ({ default: module.OrderNewPage })))
const OrderPage = lazy(() => import("./pages/orders.tsx").then((module) => ({ default: module.OrderPage })))
const OrdersPage = lazy(() => import("./pages/orders.tsx").then((module) => ({ default: module.OrdersPage })))

class PageBoundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false }

  static getDerivedStateFromError() {
    return { failed: true }
  }

  render() {
    if (this.state.failed) {
      return (
        <div className="p-6">
          <LoadError message="Раздел не открылся. Проверьте связь и повторите." onRetry={() => window.location.reload()} />
        </div>
      )
    }
    return this.props.children
  }
}

function Guard() {
  if (!getToken()) return <Navigate to="/login" replace />
  return <Shell />
}

export default function App() {
  return (
    <PageBoundary>
      <Suspense fallback={<Loading text="Открываю раздел…" />}>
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
      </Suspense>
    </PageBoundary>
  )
}
